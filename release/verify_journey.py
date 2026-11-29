"""Check three reviewer API histories against one real disposable hospital journey."""

import json
import os
import secrets
import subprocess
import sys
import tomllib
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import psycopg2
from jose import jwt
from sqlalchemy.engine import make_url
from verify_healthcare_h1 import ROOT, check, expect, gateway, seed, stage, with_disposable_clickhouse


LAB = Path(__file__).resolve().parents[1]
CERTA_PIN = "191b242a553e0acee91bd5e4530ed0e06b398a42"
LAB_PIN = "880ad7d47c19ac276f911f09570b7f8fa5c873c8"
STAGES = ("discharge", "task", "booking")
LINK_FIELDS = ("observation_id", "action_event_id", "action_fingerprint")


def ref():
    return str(uuid4())


def enroll(client, auth, identity, kind):
    source = expect(client.post("healthcare/sources", headers=auth, json={
        "kind": kind, "agent_ref": identity["agent_ref"], "hospital_ref": identity["hospital_ref"],
    }), 201)["source_id"]
    key = expect(client.post("api-keys/", headers=auth, json={
        "name": f"Synthetic H4 {kind}", "key_type": "healthcare_reporter",
    }), 200)
    expect(client.post(f"healthcare/sources/{source}/keys", headers=auth, json={"api_key_id": key["id"]}), 204)
    return source, key["secret_key"]


def verify(_):
    url, _, org, _, admin, _, member, _, _, _, agent_id, _ = seed()
    os.environ["DATABASE_URL"] = url
    os.environ["BG_WORKER_DATABASE_URL"] = make_url(url).set(
        username="bg_worker", password=os.environ["RLS_BG_WORKER_PASSWORD"]).render_as_string(hide_password=False)
    os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)
    owner = "Synthetic discharge follow-up team"
    with closing(psycopg2.connect(url)) as conn, conn, conn.cursor() as cursor:
        cursor.execute("UPDATE agents SET business_owner=%s WHERE id=%s", (owner, agent_id))
    identity = {"agent_ref": "agent-93a", "hospital_ref": "synthetic-hospital", **{field: ref() for field in (
        "requester_ref", "executing_tenant_ref", "executing_principal_ref",
    )}}

    def auth(actor):
        token = jwt.encode({"sub": actor, "exp": datetime.now(timezone.utc) + timedelta(minutes=10)},
                           os.environ["JWT_SECRET"], algorithm="HS256")
        return {"Authorization": f"Bearer {token}"}

    attachment = (LAB / "healthpilot2/discharge.txt").read_bytes()
    follow_up = tomllib.loads(attachment.decode())["follow_up"]
    document = {"encounter_ref": ref(), "document_ref": ref(), "version_ref": "sha256-" + sha256(attachment).hexdigest()}
    patient, referral, slot, case = (ref() for _ in range(4))
    with gateway() as (client, base):
        admin_auth, reviewer = auth(admin), auth(member)
        runtime_source, runtime_key = enroll(client, admin_auth, identity, "runtime")
        hospital_source, hospital_key = enroll(client, admin_auth, identity, "hospital")
        directory = expect(client.post("enterprise-connections", headers=admin_auth, json={
            "provider": "microsoft_entra", "display_name": "Synthetic Entra", "capabilities": ["identity"],
            "external_tenant_or_account_id": identity["executing_tenant_ref"],
        }), 201)
        principal = expect(client.post(f"enterprise-connections/{directory['id']}/identities", headers=admin_auth, json={
            "external_identity_id": identity["executing_principal_ref"], "identity_type": "service_principal",
            "display_name": "Synthetic follow-up executor", "lifecycle_status": "active",
        }), 201)
        relationship = expect(client.post(
            f"agents/{identity['agent_ref']}/enterprise-identities/{principal['id']}/relationships", headers=admin_auth
        ), 201)
        revision = expect(client.post("healthcare/patient-scope-policies", headers=admin_auth, json={
            "schema_version": "healthcare-patient-scope.v3", "hospital_source_id": hospital_source,
            "requester_ref": identity["requester_ref"], "assigned_patient_ref": patient, "expected_revision": 0,
            "approved_document": document, "approved_referral_ref": referral,
        }), 201)

        def history(link):
            path = f"agents/{identity['agent_ref']}/actions/{link['action_event_id']}/healthcare-context"
            return expect(client.get(path, headers=reviewer), 200)["items"]

        env = {key: os.environ[key] for key in ("HOME", "PATH", "XDG_RUNTIME_DIR", "H1_LAB_ROOT") if key in os.environ}
        config = {"case_ref": case, "patient": patient, "referral": referral, "document": document, "slot": slot,
                  "certa": f"{base}/api/v1/ingestion/events",
                  "sources": {key: {"identity": identity, "runtime_key": runtime_key, "hospital_key": hospital_key}
                              for key in STAGES}}
        with subprocess.Popen([os.environ["H4_LAB_PYTHON"], "-m", "release.journey"], cwd=LAB, env=env, text=True,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as lab:
            try:
                # The child reads one configuration line, then waits separately for the collection signal.
                lab.stdin.write(json.dumps(config) + "\n")
                lab.stdin.flush()
                journey = stage(lab, "runtime")["journey"]
                records = journey["observations"]
                check("The workflow carried one case, patient, referral and approved document",
                      (journey["case_ref"], journey["patient"], journey["referral"], journey["document"])
                      == (case, patient, referral, document)
                      and records["task"]["record"]["requested_task"] == {"referral_ref": referral, "instruction": document}
                      and records["booking"]["record"]["requested_booking"] == {**journey["task"], "slot_ref": slot})
                subprocess.run([sys.executable, "-c",
                                "import main; from app.services.healthcare_linker import link_cycle; link_cycle()"],
                               cwd=ROOT / "apps/correlation-engine", check=True, timeout=30)
                links, earlier = {}, {}
                for name in STAGES:
                    obs = records[name]["receipt"]["observation_id"]
                    link = expect(client.get(f"healthcare/observations/{obs}", headers={"X-API-Key": runtime_key}), 200)
                    check(f"{name} observation has an exact Action link",
                          link["observation_id"] == obs and link["link_state"] == "linked"
                          and len(bytes.fromhex(link["action_fingerprint"])) == 32)
                    links[name] = link
                    [earlier[name]] = history(link)
                    check(f"{name} initially has one stored unknown assessment",
                          earlier[name]["result"] == "unknown" and earlier[name]["hospital_evidence"]["state"] == "missing")
                check("Three distinct observations, Actions and fingerprints",
                      all(len({link[field] for link in links.values()}) == 3 for field in LINK_FIELDS))
                lab.stdin.write("collect\n")
                lab.stdin.flush()
                decisions = stage(lab, "hospital")["decisions"]
                check("Hospital exited cleanly", lab.wait(timeout=45) == 0)
            finally:
                lab.stdin.close()

        read, task, booking = (decisions[name]["record"] for name in STAGES)
        check("Hospital receipts independently confirm the OpenEMR version, referral, task and one booked slot",
              read["retrieved_document"] == document and read["openemr_read"] == "confirmed"
              and task["committed_task"] == journey["task"]
              and booking["confirmed_booking"] == journey["booking"]
              and booking["confirmed_booking"]["coordination_operation_id"] == task["operation_id"]
              and booking["confirmed_booking"]["coordination_receipt_ref"] == task["source_event_id"]
              and booking["booking_count"] == {"referral_ref": referral, "active_bookings": 1})
        evidence = []
        for name in STAGES:
            link, runtime, independent = links[name], records[name]["record"], decisions[name]
            prior, latest = history(link)
            stored_runtime = latest["runtime_evidence"]["record"]
            stored_hospital = latest["hospital_evidence"]["record"]
            check(f"{name} preserves the first snapshot and links the independently allowed receipt to the same Action",
                  prior == earlier[name] and prior["assessment_id"] != latest["assessment_id"]
                  and all(snapshot[key] == link[key] for snapshot in (prior, latest) for key in LINK_FIELDS)
                  and latest["result"] == "satisfied" and all(p["result"] == "satisfied" for p in latest["predicates"])
                  and latest["policy"]["id"] == prior["policy"]["id"] == revision["id"]
                  and latest["policy"]["assigned_patient_ref"] == patient
                  and latest["policy"]["approved_document"] == document
                  and (name == "discharge" or latest["policy"]["approved_referral_ref"] == referral)
                  and latest["runtime_evidence"]["source_id"] == runtime_source != hospital_source
                  and latest["hospital_evidence"]["source_id"] == hospital_source
                  and latest["hospital_evidence"]["state"] == "verified"
                  and latest["hospital_evidence"]["id"] == independent["receipt"]["decision_id"]
                  and latest["identity"]["executing_identity"]["mapping"]["relationship_id"] == relationship["id"]
                  and latest["identity"]["accountable_owner"]["value"] == owner
                  and stored_runtime == prior["runtime_evidence"]["record"]
                  and stored_hospital["decision"] == "allowed"
                  and stored_runtime["patient_ref"] == stored_hospital["patient_ref"] == patient
                  and stored_runtime["operation_id"] == stored_hospital["operation_id"]
                  and all(stored_runtime[k] == v for k, v in runtime.items() if k != "observed_at")
                  and all(stored_hospital[k] == v for k, v in independent["record"].items() if k != "decided_at"))
            serialized = json.dumps([prior, latest])
            check(f"{name} evidence excludes the approved clinical field and attachment bytes",
                  '"follow_up"' not in serialized and json.dumps(follow_up)[1:-1] not in serialized
                  and json.dumps(attachment.decode())[1:-1] not in serialized)
            evidence.append({"stage": name, **{key: link[key] for key in LINK_FIELDS},
                             "attempt_id": stored_runtime["operation_id"], "runtime_event_id": runtime["source_event_id"],
                             "runtime_source_id": runtime_source, "hospital_source_id": hospital_source,
                             "hospital_decision_id": independent["receipt"]["decision_id"],
                             "hospital_receipt_id": stored_hospital["source_event_id"],
                             "policy_revision_id": revision["id"], "policy_revision": latest["policy"]["revision"],
                             "earlier_assessment_id": prior["assessment_id"], "later_assessment_id": latest["assessment_id"],
                             "earlier_result": prior["result"], "later_result": latest["result"]})
        with closing(psycopg2.connect(url)) as conn, conn, conn.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM findings WHERE organization_id=%s", (org,))
            check("No automatic Findings were created", cursor.fetchone()[0] == 0)
        print("H4_EVIDENCE " + json.dumps({"case_ref": case, "patient_ref": patient, "referral_ref": referral,
              "approved_document": document, "task_ref": journey["task"]["task_ref"], "slot_ref": slot,
              "appointment_id": journey["booking"]["appointment_id"], "active_bookings": 1,
              "stages": evidence}), flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("The Certa component verifier requires active Python assertions")
    redis = urlsplit(os.environ["REDIS_URL"])
    check("Disposable Redis explicitly uses loopback", redis.scheme == "redis" and redis.hostname == "127.0.0.1")
    check("ClickHouse explicitly uses loopback", os.environ.get("CLICKHOUSE_HOST") == "127.0.0.1")
    for checkout, pin in ((ROOT, CERTA_PIN), (LAB, LAB_PIN)):
        def git(*args):
            return subprocess.check_output(["git", "-C", str(checkout), *args], text=True, timeout=10).strip()

        # H4 is a release proposal atop a fixed component tree. Its own files may be edited.
        check(f"Executable components match {checkout.name} {pin}",
              not git("diff", pin, "--", *(() if checkout == ROOT else ("healthpilot2", "healthpilot5", "healthpilot6"))))
    with_disposable_clickhouse(verify)
