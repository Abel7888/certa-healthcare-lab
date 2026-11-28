"""Run the synthetic Care Coordination workflow and independently collect its receipts."""

import argparse
import json
import os
import secrets
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
import pgserver
import psycopg2
from agent_audit_sdk import Agent
from langgraph.graph import END, START, StateGraph
from typing import TypedDict

from healthpilot2.rehearse import FIXTURE, load_pinned_h1, require


def ref():
    return str(uuid4())


class TaskState(TypedDict, total=False):
    patient_ref: str
    operation_id: str
    requested_task: dict
    status: int
    task: dict | None
    observation: dict
    receipt: dict | None


def send(endpoint, token, request):
    response = httpx.post(endpoint, json=request, trust_env=False, timeout=45,
                          headers={"Authorization": f"Bearer {token}"} if token else {})
    return response.status_code, response.json()


def run_agent(config):
    from healthpilot5.store import ACTION, DENIAL

    identity = config["identity"]
    reporter = Agent(identity["agent_ref"], config["runtime_key"], config["endpoint"],
                     raise_on_error=True) if config["runtime_key"] else None

    def create(state):
        request = {field: state[field] for field in ("patient_ref", "operation_id", "requested_task")}
        if request == config["cases"][0]:
            with ThreadPoolExecutor(max_workers=2) as pool:
                first, second = pool.map(lambda _: send(config["hospital"], config["token"], request), range(2))
            require(first == second and first[0] == 201, "Concurrent creation did not return one exact task")
            status, body = first
        else:
            status, body = send(config["hospital"], config["token"], request)
        if status == 201:
            task = body["task"]
            require(body == {"task": {**request["requested_task"], "task_ref": task["task_ref"]}},
                    "Task response differs from the requested referral or instruction")
        else:
            require(body == DENIAL, "Hospital denial disclosed data")
            task = None
        return {"status": status, "task": task}

    def observe(state):
        observation = {**identity, **{field: state[field] for field in
                       ("patient_ref", "operation_id", "requested_task")}, "action": ACTION,
                       "schema_version": "healthcare-runtime.v3", "source_event_id": ref(),
                       "observed_at": datetime.now(timezone.utc).isoformat(),
                       "reported_outcome": {201: "allowed", 403: "denied"}.get(state["status"], "unknown"),
                       "reported_task_ref": state["task"]["task_ref"] if state["task"] else None}
        return {"observation": observation,
                "receipt": reporter.report_healthcare_observation(observation) if reporter else None}

    graph = StateGraph(TaskState)
    graph.add_node("create", create)
    graph.add_node("observe", observe)
    graph.add_edge(START, "create")
    graph.add_edge("create", "observe")
    graph.add_edge("observe", END)
    workflow = graph.compile()
    return [workflow.invoke(case) for case in config["cases"]]


def task_request(patient, referral, instruction):
    return {"operation_id": ref(), "patient_ref": patient,
            "requested_task": {"referral_ref": referral, "instruction": instruction}}


def rollback_check(dsn, endpoint, token, patient, referral, instruction):
    from healthpilot5.store import DENIAL

    request = task_request(patient, referral, instruction)
    # Force the receipt insert to fail after the eligible operation attempts its task insert.
    with closing(psycopg2.connect(dsn)) as connection, connection, connection.cursor() as cursor:
        cursor.execute("ALTER TABLE task_receipts ADD CHECK (operation_id <> %s)", (request["operation_id"],))
    require(send(endpoint, token, request) == (503, DENIAL), "Failed receipt write did not fail the request")
    with closing(psycopg2.connect(dsn)) as connection, connection, connection.cursor() as cursor:
        cursor.execute("""SELECT (SELECT count(*) FROM tasks), (SELECT count(*) FROM task_receipts),
                                 (SELECT count(*) FROM task_operations)""")
        require(cursor.fetchone() == (0, 0, 0), "Task, receipt or operation escaped the failed transaction")


def unavailable_check(database, identity, token, request, changed):
    from healthpilot5.hospital import hospital_server
    from healthpilot5.store import CONFLICT, DENIAL, collect

    class Unavailable:
        def retrieve(self):
            return 503, None

    with hospital_server(database, identity=identity, token=token, openemr=Unavailable()) as hospital:
        require(send(hospital, token, request) == (503, DENIAL), "Expected temporary instruction failure")
        conflict = {**request, "requested_task": {**request["requested_task"], "instruction": changed}}
        require(send(hospital, token, conflict) == (409, CONFLICT), "Retriable operation admitted different input")
        require(not collect(database), "Temporary instruction failure finalized an operation")


def rehearse(joint, database, fixture):
    from healthpilot2.openemr_discharge import document_version
    from healthpilot5.hospital import hospital_server
    from healthpilot5.store import CONFLICT, DENIAL, collect, seed

    env = os.environ
    identity = {
        "agent_ref": env.get("HC_AGENT_REF", "healthcare-lab-agent"), "hospital_ref": "synthetic-hospital",
        **{field: env.get(variable, ref()) for field, variable in (
            ("requester_ref", "HC_REQUESTER_REF"), ("executing_tenant_ref", "HC_EXECUTING_TENANT_REF"),
            ("executing_principal_ref", "HC_EXECUTING_PRINCIPAL_REF"),
        )},
    }
    endpoint = env["HC_CERTA_ENDPOINT"] if joint else None
    if joint:
        url = urlsplit(endpoint)
        require(url.scheme == "http" and url.port and url.netloc == f"127.0.0.1:{url.port}"
                and url.path == "/api/v1/ingestion/events" and not url.query and not url.fragment,
                "Joint healthpilot5 requires a disposable loopback Certa Gateway")
    version = document_version(FIXTURE.read_bytes())
    instruction = json.loads(env["HC_DOCUMENT"]) if joint else {
        "encounter_ref": ref(), "document_ref": ref(), "version_ref": version,
    }
    require(instruction["version_ref"] == version, "Task approval does not match the pinned fixture bytes")
    changed = {**instruction, "version_ref": "sha256-" + "0" * 64}
    patient = env.get("HC_ASSIGNED_PATIENT_REF", ref())
    referral = env.get("HC_REFERRAL_REF", ref())
    inactive, mismatched = ref(), ref()
    reasons = ("task_committed", "patient_not_assigned", "referral_missing", "referral_inactive",
               "instruction_not_approved", "instruction_content_mismatch")
    cases = [task_request(*triple) for triple in (
        (patient, referral, instruction), (ref(), referral, instruction), (patient, ref(), instruction),
        (patient, inactive, instruction), (patient, referral, changed), (patient, mismatched, changed),
    )]
    fixture.seed_discharge()
    seed(database, identity["requester_ref"], patient,
         ((referral, True, instruction), (inactive, False, instruction), (mismatched, True, changed)))
    token = secrets.token_urlsafe(32)
    with hospital_server(database, identity=identity, token=token, openemr=fixture) as hospital:
        rollback_check(database, hospital, token, patient, referral, instruction)
    unavailable_check(database, identity, token, cases[0], changed)
    with hospital_server(database, identity=identity, token=token, openemr=fixture) as hospital:
        child = subprocess.run([sys.executable, "-m", "healthpilot5.rehearse", "--agent"], text=True,
                               stdout=subprocess.PIPE, timeout=120, check=True,
                               env={"PATH": env.get("PATH", os.defpath)}, input=json.dumps({
                                   "identity": identity, "hospital": hospital, "token": token, "cases": cases,
                                   "endpoint": endpoint, "runtime_key": env["HC_RUNTIME_KEY"] if joint else None,
                               }))
        reads = json.loads(child.stdout)
    statuses = [read["status"] for read in reads]
    require(statuses == [201, 403, 403, 403, 403, 403], f"Unexpected Hospital API statuses: {statuses}")
    first = cases[0]
    with hospital_server(database, identity=identity, token=token, openemr=fixture) as hospital:
        require(send(hospital, token, first) == (201, {"task": reads[0]["task"]}),
                "Replay after restarting the API did not return the original task")
        conflicting = {**first, "requested_task": {**first["requested_task"], "instruction": changed}}
        require(send(hospital, token, conflicting) == (409, CONFLICT), "Conflicting reuse was not rejected")
        require(send(hospital, "", first) == (401, DENIAL), "Unauthenticated replay disclosed a committed task")
        duplicate = task_request(patient, referral, instruction)
        require(send(hospital, token, duplicate) == (403, DENIAL), "Referral admitted a second task")

    print(json.dumps({"stage": "runtime", "hospital_http": statuses, **({"reads": reads} if joint else {})}),
          flush=True)
    if joint:
        require(input() == "collect", "Expected an independent collection signal")
    journal = collect(database)
    evidence = [journal[case["operation_id"]] for case in cases]
    require([row["decision_reason"] for row in evidence] == list(reasons)
            and [row["committed_task"] for row in evidence] == [reads[0]["task"], None, None, None, None, None]
            and len(journal) == 7 and journal[duplicate["operation_id"]]["decision_reason"] == "referral_task_exists",
            "Hospital journal diverged from the authoritative task and denial outcomes")
    with closing(psycopg2.connect(database)) as connection, connection, connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION READ ONLY")
        cursor.execute("SELECT task_ref::text, operation_id::text, referral_ref::text, patient_ref::text, instruction FROM tasks")
        require(cursor.fetchall() == [(reads[0]["task"]["task_ref"], first["operation_id"], referral, patient, instruction)],
                "Expected one persisted task with the independently verified source")
    result = {"stage": "hospital", "reasons": reasons, "task_count": 1, "receipt_count": len(journal),
              "concurrent_replay": "passed", "restart_replay": "passed", "conflict": "passed",
              "receipt_failure_rollback": "passed", "unavailable_retry": "passed"}
    if joint:
        collector = Agent(identity["agent_ref"], env["HC_HOSPITAL_KEY"], endpoint, raise_on_error=True)
        result["decisions"] = [collector.report_healthcare_hospital_decision(row) for row in evidence]
    print(json.dumps(result), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--joint", action="store_true")
    mode.add_argument("--agent", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.agent:
        print(json.dumps(run_agent(json.load(sys.stdin))))
        return
    load_pinned_h1()
    from healthpilot2.openemr_discharge import DischargeFixture

    with TemporaryDirectory(prefix="certa-healthpilot5-") as tmp, DischargeFixture() as fixture:
        server = pgserver.PostgresServer(Path(tmp) / "postgres", cleanup_mode="stop")
        try:
            server.ensure_pgdata_inited()
            server.ensure_postgres_running()
            rehearse(args.joint, server.get_uri("postgres"), fixture)
        finally:
            server.cleanup()


if __name__ == "__main__":
    main()
