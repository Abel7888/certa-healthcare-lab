"""Disposable portal reporting and exact Certa Action verification."""

import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit
from uuid import UUID

import httpx


def loopback_origin(value):
    url = urlsplit(value)
    if (url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port
            or url.netloc != f"127.0.0.1:{url.port}" or url.path not in ("", "/")
            or url.query or url.fragment):
        raise ValueError("Use an explicit HTTP loopback origin and port for disposable Certa")
    return f"http://{url.netloc}"


def gateway_origin(endpoint):
    suffix = "/api/v1/ingestion/events"
    if not endpoint.endswith(suffix):
        raise ValueError("Expected the Certa ingestion endpoint")
    return loopback_origin(endpoint.removesuffix(suffix))


def request(method, url, headers, **kwargs):
    response = httpx.request(method, url, headers=headers, timeout=10, trust_env=False, **kwargs)
    response.raise_for_status()
    return response.json()


def reporting_process(mode, **payload):
    child = subprocess.run(
        [sys.executable, "-m", "healthpilot4.reporting", mode],
        input=json.dumps(payload), capture_output=True, text=True, timeout=20, check=True,
        env={name: os.environ[name] for name in ("PATH", "H1_LAB_ROOT") if name in os.environ},
    )
    return json.loads(child.stdout)


def publish(mode):
    payload = json.load(sys.stdin)
    if mode == "runtime":
        route = "observations"
        record = payload["observation"]
    elif mode == "hospital":
        from healthpilot2.rehearse import load_pinned_h1

        load_pinned_h1()
        from healthcare.hospital import collect_hospital_decisions

        route = "hospital-decisions"
        [record] = [
            row for row, _ in collect_hospital_decisions(Path(payload["journal"]))
            if row["operation_id"] == payload["operation"]
            and row["source_event_id"] == payload["hospital_receipt"]
        ]
    elif mode in ("task", "booking"):
        if mode == "task":
            from healthpilot5.store import collect
        else:
            from healthpilot6.store import collect

        route = "hospital-decisions"
        record = collect(payload["dsn"])[payload["operation"]]
        if record["source_event_id"] != payload["hospital_receipt"]:
            raise ValueError("Hospital receipt did not match the executor operation")
    else:
        raise ValueError("Invalid evidence publisher")
    base = loopback_origin(payload["base"])
    return request("POST", f"{base}/api/v1/healthcare/{route}", {"X-API-Key": payload["key"]}, json=record)


class CertaEvidence:
    def __init__(self, env, source=None):
        if env.get("H1_DISPOSABLE_STACK") != "1":
            raise ValueError("Certa reporting requires H1_DISPOSABLE_STACK=1")
        self.base = gateway_origin(env["HC_CERTA_ENDPOINT"])
        self.web = loopback_origin(env["HC_CERTA_WEB_ORIGIN"])
        self.runtime_key = source["runtime_key"] if source else env["HC_RUNTIME_KEY"]
        self.hospital_key = source["hospital_key"] if source else env["HC_HOSPITAL_KEY"]
        self.reviewer = {"Authorization": f"Bearer {env['HC_REVIEWER_TOKEN']}"}
        if not self.runtime_key or not self.hospital_key or self.runtime_key == self.hospital_key or not env["HC_REVIEWER_TOKEN"]:
            raise ValueError("Separate runtime, hospital and reviewer credentials are required")

    def advance(self, result, journal, stage="hospital"):
        evidence = result["certa"]
        observation = evidence["observation"]
        if "observation_id" not in evidence:
            published = reporting_process("runtime", base=self.base, key=self.runtime_key, observation=observation)
            if published["source_event_id"] != observation["source_event_id"]:
                raise ValueError("Certa runtime receipt did not match the observation")
            evidence["observation_id"] = str(UUID(published["observation_id"]))

        link = request("GET", f"{self.base}/api/v1/healthcare/observations/{evidence['observation_id']}",
                       {"X-API-Key": self.runtime_key})
        if link["observation_id"] != evidence["observation_id"] or link["source_event_id"] != observation["source_event_id"]:
            raise ValueError("Certa returned a different observation")
        if link["link_state"] != "linked":
            return
        event = str(UUID(link["action_event_id"]))
        fingerprint = link["action_fingerprint"]
        if len(fingerprint) != 64 or len(bytes.fromhex(fingerprint)) != 32:
            raise ValueError("Invalid Action fingerprint")
        agent = observation["agent_ref"]
        path = f"/agents/{quote(agent, safe='')}/actions/{event}/healthcare-context"
        history = request("GET", f"{self.base}/api/v1{path}", self.reviewer)["items"]
        matching = [row for row in history if row["action_event_id"] == event
                    and row["action_fingerprint"] == fingerprint and row["observation_id"] == evidence["observation_id"]
                    and row["runtime_evidence"]["record"]["operation_id"] == result["operation"]]
        initial = next((row for row in matching
                        if row["result"] == "unknown" and row["hospital_evidence"]["state"] == "missing"), None)
        if initial is None:
            return
        if initial != evidence.setdefault("initial", initial):
            raise ValueError("The earlier unknown assessment changed")

        if "decision_id" not in evidence:
            location = {"journal": str(journal)} if stage == "hospital" else {"dsn": journal}
            accepted = reporting_process(stage, base=self.base, key=self.hospital_key,
                                         **location, operation=result["operation"],
                                         hospital_receipt=result["receipt"])
            if accepted["source_event_id"] != result["receipt"]:
                raise ValueError("Certa hospital receipt did not match the journal")
            evidence["decision_id"] = str(UUID(accepted["decision_id"]))
            return

        expected = "allowed" if result["status"] in (200, 201) else "denied"
        for row in matching:
            hospital = row["hospital_evidence"]
            if hospital["state"] != "verified" or hospital["id"] != evidence["decision_id"]:
                continue
            record = hospital["record"]
            if (row["result"] != "satisfied" or row["assessment_id"] == initial["assessment_id"]
                    or row["policy"]["id"] != initial["policy"]["id"]
                    or record["operation_id"] != result["operation"] or record["source_event_id"] != result["receipt"]
                    or record["decision"] != expected):
                raise ValueError("The exact Certa Action did not verify the hospital decision")
            identity = row["identity"]
            evidence.update(action=event, fingerprint=fingerprint,
                            url=f"{self.web}/systems/{quote(agent, safe='')}/activity/{event}",
                            verified={"result": row["result"], "assessment": row["assessment_id"],
                                      "unknown_assessment": initial["assessment_id"],
                                      "policy": f'{row["policy"]["id"]} (revision {row["policy"]["revision"]})',
                                      "requester": identity["requester"]["ref"],
                                      "executor": identity["executing_identity"]["principal_ref"],
                                      "owner": identity["accountable_owner"]["value"], "agent": agent})
            return


if __name__ == "__main__":
    print(json.dumps(publish(sys.argv[1])))
