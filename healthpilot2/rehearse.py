"""Exercise the hospital read through LangGraph, then collect hospital evidence."""

import argparse
import json
import os
import secrets
import subprocess
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypedDict
from uuid import uuid4

import httpx
from langgraph.graph import END, START, StateGraph


ENTERPRISE_PIN = "83fdbf78ff00926bdb52c9c852db5cc369b4d689"
FIXTURE = Path(__file__).with_name("discharge.txt")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def load_pinned_h1():
    root = Path(os.environ["H1_LAB_ROOT"]).resolve(strict=True)
    for args, expected in ((["rev-parse", "HEAD"], ENTERPRISE_PIN),
                           (["status", "--porcelain", "--", "healthcare"], "")):
        result = subprocess.run(["git", "-C", str(root), *args], text=True, capture_output=True,
                                timeout=10, check=True)
        require(result.stdout.strip() == expected, "H1_LAB_ROOT must contain the unchanged pinned enterprise fixture")
    sys.path.insert(0, str(root))


class ReadState(TypedDict, total=False):
    patient_ref: str
    operation_id: str
    requested_document: dict
    status: int
    observation: dict
    receipt: dict


def run_agent():
    from healthpilot2.hospital import ACTION, DENIAL

    config = json.load(sys.stdin)
    identity = config["identity"]
    reporter = None
    if config["runtime_key"]:
        from agent_audit_sdk import Agent

        reporter = Agent(identity["agent_ref"], config["runtime_key"], config["endpoint"], raise_on_error=True)

    def read(state):
        payload = {field: state[field] for field in ("patient_ref", "operation_id", "requested_document")}
        response = httpx.post(config["hospital"], json=payload, trust_env=False, timeout=60,
                              headers={"Authorization": f"Bearer {config['hospital_token']}"})
        if response.status_code == 200:
            require(response.json() == {"document": state["requested_document"], "follow_up": config["follow_up"]},
                    "Hospital output did not match the approved version and allowed fields")
        else:
            require(response.json() == DENIAL, "Hospital denial disclosed information")
        return {"status": response.status_code}

    def observe(state):
        observation = {**identity, **{field: state[field] for field in
                       ("patient_ref", "operation_id", "requested_document")}, "action": ACTION,
                       "schema_version": "healthcare-runtime.v2", "source_event_id": str(uuid4()),
                       "observed_at": datetime.now(timezone.utc).isoformat(),
                       "reported_outcome": {200: "allowed", 403: "denied"}.get(state["status"], "unknown")}
        receipt = reporter.report_healthcare_observation(observation) if reporter else None
        return {"observation": observation, "receipt": receipt}

    graph = StateGraph(ReadState)
    graph.add_node("read", read)
    graph.add_node("observe", observe)
    graph.add_edge(START, "read")
    graph.add_edge("read", "observe")
    graph.add_edge("observe", END)
    workflow = graph.compile()
    print(json.dumps([workflow.invoke({"patient_ref": patient, "operation_id": str(uuid4()),
                                     "requested_document": config["document"]}) for patient in config["patients"]]))


def check_rejections(directory, fixture, assigned, document, identity, token):
    from healthcare.hospital import collect_hospital_decisions
    from healthpilot2.hospital import DENIAL, hospital_server

    wrong_version = {**document, "version_ref": "sha256-" + "0" * 64}
    path = directory / "negative.sqlite"
    headers = {"Authorization": f"Bearer {token}"}

    def request(endpoint, requested):
        response = httpx.post(endpoint, headers=headers, trust_env=False, timeout=60, json={
            "operation_id": str(uuid4()), "patient_ref": assigned, "requested_document": requested,
        })
        require(response.json() == DENIAL, "Negative case leaked discharge information")
        return response.status_code

    with hospital_server(path, openemr=fixture, assigned=assigned, document=document,
                         identity=identity, token=token) as endpoint:
        missing = {k: v for k, v in document.items() if k != "version_ref"}
        require(request(endpoint, missing) == 400, "Hospital accepted a missing requested version")
        variants = (wrong_version, {**document, "encounter_ref": str(uuid4())},
                    {**document, "document_ref": str(uuid4())})
        require([request(endpoint, variant) for variant in variants] == [403, 403, 403],
                "Hospital accepted an unapproved version, encounter or document")
    require([(r["openemr_read"], status) for r, status in collect_hospital_decisions(path)]
            == [("not_requested", None)] * 3, "Rejected requests reached OpenEMR")

    # This isolated negative case pins approval to different bytes. OpenEMR
    # still serves the seeded bytes, so the receipt must identify that version.
    mismatch = directory / "mismatch.sqlite"
    with hospital_server(mismatch, openemr=fixture, assigned=assigned, document=wrong_version,
                         identity=identity, token=token) as endpoint:
        require(request(endpoint, wrong_version) == 503, "Hospital disclosed mismatched content")
    [(record, upstream)] = collect_hospital_decisions(mismatch)
    require(upstream == 200 and record["decision"] == "unavailable" and record["retrieved_document"] == document,
            "Hospital receipt did not identify the actual version on mismatch")


def rehearse(joint):
    from healthcare.hospital import collect_hospital_decisions
    from healthpilot2.hospital import hospital_server
    from healthpilot2.openemr_discharge import DischargeFixture, document_version

    env = os.environ
    identity = {
        "agent_ref": env.get("HC_AGENT_REF", "healthcare-lab-agent"), "hospital_ref": "synthetic-hospital",
        **{field: env.get(variable, str(uuid4())) for field, variable in (
            ("requester_ref", "HC_REQUESTER_REF"), ("executing_tenant_ref", "HC_EXECUTING_TENANT_REF"),
            ("executing_principal_ref", "HC_EXECUTING_PRINCIPAL_REF"),
        )},
    }
    endpoint = env["HC_CERTA_ENDPOINT"] if joint else None
    if joint:
        from urllib.parse import urlsplit

        url = urlsplit(endpoint)
        require(url.scheme == "http" and url.netloc == f"127.0.0.1:{url.port}"
                and url.port and url.path == "/api/v1/ingestion/events" and not url.query and not url.fragment,
                "Joint healthpilot2 requires a disposable loopback Certa Gateway")
    content = FIXTURE.read_bytes()
    version = document_version(content)
    document = json.loads(env["HC_DOCUMENT"]) if joint else {
        "encounter_ref": str(uuid4()), "document_ref": str(uuid4()), "version_ref": version,
    }
    require(document["version_ref"] == version, "Certa approval does not match the pinned fixture bytes")
    patient = env.get("HC_ASSIGNED_PATIENT_REF", str(uuid4()))
    token = secrets.token_urlsafe(32)
    with TemporaryDirectory(prefix="certa-healthpilot2-") as location, DischargeFixture() as fixture:
        directory = Path(location)
        journal = directory / "decisions.sqlite"
        fixture.seed_discharge()
        unauthenticated = fixture.fhir(f"Binary/{fixture.document}", authenticated=False).status_code
        require(unauthenticated in (401, 403), "OpenEMR Binary read must enforce authentication")
        with hospital_server(journal, openemr=fixture, assigned=patient, document=document,
                             identity=identity, token=token) as hospital:
            child = subprocess.run([sys.executable, "-m", "healthpilot2.rehearse", "--agent"], text=True,
                                   stdout=subprocess.PIPE, timeout=120, check=True,
                                   env={"PATH": env.get("PATH", os.defpath), "H1_LAB_ROOT": env["H1_LAB_ROOT"]},
                                   input=json.dumps({
                                       "identity": identity, "hospital": hospital, "hospital_token": token,
                                       "document": document, "follow_up": tomllib.loads(content.decode())["follow_up"],
                                       "patients": [patient, str(uuid4())], "endpoint": endpoint,
                                       "runtime_key": env["HC_RUNTIME_KEY"] if joint else None,
                                   }))
        reads = json.loads(child.stdout)
        statuses = [read["status"] for read in reads]
        require(statuses == [200, 403], f"Unexpected Hospital API decisions: {statuses}")
        print(json.dumps({"stage": "runtime", "hospital_http": statuses, "openemr_unauthenticated": unauthenticated,
                          **({"reads": reads} if joint else {})}), flush=True)
        if joint:
            require(input() == "collect", "Expected independent collection signal")
        collected = collect_hospital_decisions(journal)
        require([(row["decision"], row["openemr_read"], status) for row, status in collected]
                == [("allowed", "confirmed", 200), ("denied", "not_requested", None)],
                "Hospital journal failed independent decision verification")
        require([row["operation_id"] for row, _ in collected] == [read["operation_id"] for read in reads]
                and [row["retrieved_document"] for row, _ in collected] == [document, None],
                "Independent evidence did not bind the operations and actual document version")
        check_rejections(directory, fixture, patient, document, identity, token)
        evidence = {"stage": "hospital", "openemr_upstream_http": [status for _, status in collected],
                    "hospital_evidence": [row["openemr_read"] for row, _ in collected], "document_version": version,
                    "version_rejection_checks": "passed"}
        if joint:
            from agent_audit_sdk import Agent

            collector = Agent(identity["agent_ref"], env["HC_HOSPITAL_KEY"], endpoint, raise_on_error=True)
            evidence["decisions"] = [collector.report_healthcare_hospital_decision(row) for row, _ in collected]
        print(json.dumps(evidence), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--joint", action="store_true")
    mode.add_argument("--agent", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    load_pinned_h1()
    run_agent() if args.agent else rehearse(args.joint)
