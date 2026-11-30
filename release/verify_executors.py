"""Verify the H4.1 three-executor journey on the pinned disposable stack."""

import json
import os
import secrets
import subprocess
import sys
import tomllib
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from urllib.parse import urlsplit
from uuid import uuid4

import psycopg2
from jose import jwt
from sqlalchemy.engine import make_url

from release.verify_journey import (
    CERTA_PIN, LAB, LINK_FIELDS, ROOT, STAGES, check, enroll, expect, gateway, ref, seed, stage,
    with_disposable_clickhouse,
)


H40_PIN = "e0003a2e32fa5c95349b29378391dd2f7c8a3004"
NAMES = {"discharge": "Patient Services", "task": "Care Coordination", "booking": "Scheduling"}


def auth(actor):
    token = jwt.encode({"sub": actor, "exp": datetime.now(timezone.utc) + timedelta(minutes=15)},
                       os.environ["JWT_SECRET"], algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


def api_key(secret):
    return {"X-API-Key": secret}


def register(url, org, tenant, requester):
    actors = {}
    with closing(psycopg2.connect(url)) as conn, conn, conn.cursor() as cursor:
        for step, name in NAMES.items():
            agent = f"h41-{name.lower().replace(' ', '-')}"
            owner = f"Synthetic {name} Lead"
            cursor.execute("""INSERT INTO agents (id, agent_id, name, organization_id, environment,
                              lifecycle_state, is_enabled, is_deleted, business_owner)
                              VALUES (%s,%s,%s,%s,'test','registered',TRUE,FALSE,%s)""",
                           (str(uuid4()), agent, name, org, owner))
            actors[step] = {"identity": {"agent_ref": agent, "hospital_ref": "synthetic-hospital",
                                         "requester_ref": requester, "executing_tenant_ref": tenant,
                                         "executing_principal_ref": ref()}, "owner": owner}
    return actors


def bind(client, admin, actors, case, tenant):
    directory = expect(client.post("enterprise-connections", headers=admin, json={
        "provider": "microsoft_entra", "display_name": "Synthetic Entra", "capabilities": ["identity"],
        "external_tenant_or_account_id": tenant,
    }), 201)
    for name, actor in actors.items():
        identity = actor["identity"]
        for kind in ("runtime", "hospital"):
            actor[f"{kind}_source"], actor[f"{kind}_key"] = enroll(client, admin, identity, kind)
        principal = expect(client.post(f"enterprise-connections/{directory['id']}/identities", headers=admin, json={
            "external_identity_id": identity["executing_principal_ref"], "identity_type": "service_principal",
            "display_name": f"Synthetic {NAMES[name]} executor", "lifecycle_status": "active",
        }), 201)
        actor["identity_id"], actor["relationship"] = principal["id"], expect(client.post(
            f"agents/{identity['agent_ref']}/enterprise-identities/{principal['id']}/relationships", headers=admin,
        ), 201)["id"]
        actor["policy"] = expect(client.post("healthcare/patient-scope-policies", headers=admin, json={
            "schema_version": "healthcare-patient-scope.v3", "hospital_source_id": actor["hospital_source"],
            "requester_ref": identity["requester_ref"], "assigned_patient_ref": case["patient_ref"],
            "expected_revision": 0, "approved_document": case["document"], "approved_referral_ref": case["referral_ref"],
        }), 201)
    for field in ("agent_ref", "executing_principal_ref"):
        check(f"Three distinct {field} bindings", len({actor["identity"][field] for actor in actors.values()}) == 3)
    check("All three ownership, relationship and policy records are distinct",
          all(len({actor[field] for actor in actors.values()}) == 3 for field in ("owner", "relationship", "identity_id"))
          and len({actor["policy"]["id"] for actor in actors.values()}) == 3)
    for suffix in ("source", "key"):
        check(f"All six runtime and hospital {suffix} bindings are distinct",
              len({actor[f"{kind}_{suffix}"] for actor in actors.values() for kind in ("runtime", "hospital")}) == 6)


def run_hospital(client, base, actors, case, slot, reviewer):
    config = {"case": case, "slot": slot, "certa": f"{base}/api/v1/ingestion/events",
              "sources": {name: {k: actor[k] for k in ("identity", "runtime_key", "hospital_key")}
                          for name, actor in actors.items()}}
    env = {key: os.environ[key] for key in ("HOME", "PATH", "XDG_RUNTIME_DIR", "H1_LAB_ROOT") if key in os.environ}
    with subprocess.Popen([os.environ["H4_LAB_PYTHON"], "-m", "release.executors"], cwd=LAB, env=env,
                          text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as lab:
        try:
            lab.stdin.write(json.dumps(config) + "\n")
            lab.stdin.flush()
            result = stage(lab, "runtime")
            steps, denials = result["steps"], result["denials"]
            operations = [steps[name]["record"]["operation_id"] for name in STAGES]
            check("Three isolated runtime child processes share one case and pass only its prior operation",
                  len({step["pid"] for step in steps.values()}) == 3
                  and all(step["pid"] != lab.pid and step["case"] == case for step in steps.values())
                  and len(set(operations)) == 3
                  and [steps[name]["previous_operation_id"] for name in STAGES] == [None, *operations[:-1]])
            check("All cross-role calls and substituted case, patient and referral calls were denied",
                  len(denials) == 14 and all(item["status"] == 403 for item in denials)
                  and {kind: sum(item["kind"] == kind for item in denials)
                       for kind in ("wrong_role", "wrong_case", "substituted_patient", "substituted_referral")}
                  == {"wrong_role": 6, "wrong_case": 3, "substituted_patient": 3, "substituted_referral": 2})
            subprocess.run([sys.executable, "-c",
                            "import main; from app.services.healthcare_linker import link_cycle; link_cycle()"],
                           cwd=ROOT / "apps/correlation-engine", check=True, timeout=30)
            before = {}
            for name, actor in actors.items():
                step = steps[name]
                obs = step["receipt"]["observation_id"]
                link = expect(client.get(f"healthcare/observations/{obs}", headers=api_key(actor["runtime_key"])), 200)
                path = f"agents/{actor['identity']['agent_ref']}/actions/{link['action_event_id']}/healthcare-context"
                [prior] = expect(client.get(path, headers=reviewer), 200)["items"]
                check(f"{name} has an exact Action link and independently missing evidence before collection",
                      link["observation_id"] == obs and link["link_state"] == "linked"
                      and len(bytes.fromhex(link["action_fingerprint"])) == 32
                      and all(prior[key] == link[key] for key in LINK_FIELDS)
                      and prior["result"] == "unknown" and prior["hospital_evidence"]["state"] == "missing")
                before[name] = {"link": link, "path": path, "prior": prior}
                for other, foreign in actors.items():
                    if name == other:
                        continue
                    check(f"{other} runtime key cannot write or read {name} observations",
                          client.post("healthcare/observations", headers=api_key(foreign["runtime_key"]),
                                      json=step["record"]).status_code == 403
                          and client.get(f"healthcare/observations/{obs}",
                                         headers=api_key(foreign["runtime_key"])).status_code == 404)
            check("Three unique observation, Action and fingerprint chains",
                  all(len({row["link"][field] for row in before.values()}) == 3 for field in LINK_FIELDS))
            lab.stdin.write("collect\n")
            lab.stdin.flush()
            audit = stage(lab, "hospital")
            check("Read-only hospital collector ran separately from hospital and all executors",
                  audit["pid"] != lab.pid and audit["pid"] not in {step["pid"] for step in steps.values()})
            check("Only one task, booking, reservation, outbox event and operation per write stage reached persistence",
                  audit["counts"] == [1, 1, 1, 1, 1, 1])
            check("Hospital exited cleanly", lab.wait(timeout=45) == 0)
            return steps, before, audit["decisions"], denials
        finally:
            lab.stdin.close()


def verify(_clickhouse, *, on_verified=None):
    url, _, org, _, admin, _, member, foreign, _, _, _, _ = seed()
    os.environ["DATABASE_URL"] = url
    os.environ["BG_WORKER_DATABASE_URL"] = make_url(url).set(
        username="bg_worker", password=os.environ["RLS_BG_WORKER_PASSWORD"]).render_as_string(hide_password=False)
    os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)
    tenant, requester, slot = ref(), ref(), ref()
    attachment = (LAB / "healthpilot2/discharge.txt").read_bytes()
    follow_up = tomllib.loads(attachment.decode())["follow_up"]
    case = {"case_ref": ref(), "patient_ref": ref(), "referral_ref": ref(),
            "document": {"encounter_ref": ref(), "document_ref": ref(), "version_ref": "sha256-" + sha256(attachment).hexdigest()}}
    actors = register(url, org, tenant, requester)
    with gateway() as (client, base):
        reviewer = auth(member)
        bind(client, auth(admin), actors, case, tenant)
        steps, before, decisions, denials = run_hospital(client, base, actors, case, slot, reviewer)
        discharge, task, booking = (decisions[name]["record"] for name in STAGES)
        committed, booked = task["committed_task"], booking["confirmed_booking"]
        check("Independent receipts confirm the exact discharge, task, appointment and unique active booking",
              discharge["retrieved_document"] == case["document"] and discharge["openemr_read"] == "confirmed"
              and committed == steps["task"]["task"] and booked == steps["booking"]["booking"]
              and committed["instruction"] == booked["instruction"] == case["document"]
              and committed["referral_ref"] == booked["referral_ref"] == case["referral_ref"]
              and booked["slot_ref"] == slot and booked["task_ref"] == committed["task_ref"]
              and booked["coordination_operation_id"] == task["operation_id"]
              and booked["coordination_receipt_ref"] == task["source_event_id"]
              and booking["booking_count"] == {"referral_ref": case["referral_ref"], "active_bookings": 1})
        evidence = []
        for name, actor in actors.items():
            link, path, baseline = (before[name][k] for k in ("link", "path", "prior"))
            runtime, decision = steps[name]["record"], decisions[name]
            prior, latest = expect(client.get(path, headers=reviewer), 200)["items"]
            obs = latest["runtime_evidence"]["record"]
            receipt = latest["hospital_evidence"]["record"]
            policy = latest["policy"]
            provenance = latest["identity"]["executing_identity"]
            check(f"{name} exact reviewer history preserves its unknown assessment and binds the hospital receipt",
                  prior == baseline and prior["assessment_id"] != latest["assessment_id"]
                  and all(latest[field] == link[field] for field in LINK_FIELDS)
                  and latest["result"] == "satisfied" and all(p["result"] == "satisfied" for p in latest["predicates"])
                  and policy["id"] == prior["policy"]["id"] == actor["policy"]["id"]
                  and policy["assigned_patient_ref"] == case["patient_ref"] and policy["approved_document"] == case["document"]
                  and (name == "discharge" or policy["approved_referral_ref"] == case["referral_ref"])
                  and latest["runtime_evidence"]["source_id"] == actor["runtime_source"]
                  and obs == prior["runtime_evidence"]["record"]
                  and latest["hospital_evidence"]["source_id"] == actor["hospital_source"]
                  and latest["hospital_evidence"]["id"] == decision["receipt"]["decision_id"]
                  and latest["hospital_evidence"]["state"] == "verified" and receipt["decision"] == "allowed"
                  and obs["operation_id"] == receipt["operation_id"]
                  and obs["patient_ref"] == receipt["patient_ref"] == case["patient_ref"]
                  and all(obs[k] == receipt[k] == v for k, v in actor["identity"].items())
                  and all(obs[k] == v for k, v in runtime.items() if k != "observed_at")
                  and all(receipt[k] == v for k, v in decision["record"].items() if k != "decided_at"))
            check(f"{name} requester, accountable owner and reviewed service-principal identity are explicit",
                  latest["identity"]["requester"]["ref"] == requester
                  and latest["identity"]["requester"]["provenance"] == "runtime_report"
                  and latest["identity"]["accountable_owner"]["value"] == actor["owner"]
                  and provenance["tenant_ref"] == tenant
                  and provenance["principal_ref"] == actor["identity"]["executing_principal_ref"]
                  and provenance["mapping"]["identity_id"] == actor["identity_id"]
                  and provenance["mapping"]["relationship_id"] == actor["relationship"]
                  and provenance["mapping"]["state"] == "reviewed_service_principal"
                  and provenance["mapping"]["identity_source"] == "manual")
            check(f"{name} reviewer history rejects a foreign tenant and stores no clinical text",
                  client.get(path, headers=auth(foreign)).status_code == 404
                  and '"follow_up"' not in json.dumps([prior, latest])
                  and json.dumps(follow_up)[1:-1] not in json.dumps([prior, latest]))
            for other, wrong in actors.items():
                if name == other:
                    continue
                check(f"{other} hospital source cannot submit {name} receipts",
                      client.post("healthcare/hospital-decisions", headers=api_key(wrong["hospital_key"]),
                                  json=decision["record"]).status_code == 403)
            evidence.append({"stage": name, "agent_name": NAMES[name], **actor["identity"], "owner": actor["owner"],
                             "relationship_id": actor["relationship"], **{field: link[field] for field in LINK_FIELDS},
                             "operation_id": obs["operation_id"], "previous_operation_id": steps[name]["previous_operation_id"],
                             "runtime_source_id": actor["runtime_source"], "runtime_event_id": obs["source_event_id"],
                             "hospital_source_id": actor["hospital_source"], "hospital_receipt_id": receipt["source_event_id"],
                             "hospital_decision_id": decision["receipt"]["decision_id"],
                             "policy_revision_id": policy["id"], "policy_revision": policy["revision"],
                             "earlier_assessment_id": prior["assessment_id"], "later_assessment_id": latest["assessment_id"],
                             "earlier_result": prior["result"], "later_result": latest["result"]})
        with closing(psycopg2.connect(url)) as conn, conn, conn.cursor() as cursor:
            cursor.execute("""SELECT (SELECT count(*) FROM healthcare_observations WHERE organization_id=%s),
                                     (SELECT count(*) FROM healthcare_hospital_decisions WHERE organization_id=%s),
                                     (SELECT count(*) FROM findings WHERE organization_id=%s)""", (org, org, org))
            check("Denied reports created neither extra evidence nor automatic Findings", cursor.fetchone() == (3, 3, 0))
        result = {**case, "task_ref": committed["task_ref"], "appointment_id": booked["appointment_id"], "slot_ref": slot,
                  "booking_count": booking["booking_count"], "stages": evidence, "denials": denials}
        print("H41_EVIDENCE " + json.dumps(result), flush=True)
        if on_verified is not None:
            on_verified(result, base)


def run(callback=verify):
    if not __debug__:
        raise RuntimeError("Disposable verification requires active Python assertions")
    redis = urlsplit(os.environ["REDIS_URL"])
    check("Disposable Redis and ClickHouse explicitly use loopback",
          redis.scheme == "redis" and redis.hostname == os.environ.get("CLICKHOUSE_HOST") == "127.0.0.1")
    for checkout, pin, paths in ((ROOT, CERTA_PIN, ()),
                                 (LAB, H40_PIN, ("healthpilot2", "healthpilot5", "healthpilot6",
                                                "release/journey.py", "release/verify_journey.py"))):
        check(f"Protected executable components match {checkout.name} {pin}",
              subprocess.run(["git", "-C", str(checkout), "diff", "--quiet", pin, "--", *paths], timeout=10).returncode == 0)
    with_disposable_clickhouse(callback)


if __name__ == "__main__":
    run()
