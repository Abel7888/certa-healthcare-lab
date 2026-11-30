"""Run synthetic Scheduling and collect the hospital audit outbox independently."""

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
from typing import TypedDict
from urllib.parse import urlsplit

import httpx
import pgserver
import psycopg2
from agent_audit_sdk import Agent
from langgraph.graph import END, START, StateGraph

from healthpilot2.rehearse import FIXTURE, load_pinned_h1, require
from healthpilot5.rehearse import ref, send as send_task, task_request
from healthpilot6.store import ACTION, CONFLICT, DENIAL, collect, seed_slots


class SchedulingState(TypedDict, total=False):
    label: str
    request: dict
    status: int | None
    booking: dict | None
    results: list[dict]
    recovery_attempt_id: str
    response_timeout: float


def send(endpoint, token, request, timeout=15):
    if request["attempt_kind"] == "reconcile":
        endpoint += "/reconcile"
    response = httpx.post(endpoint, json={k: v for k, v in request.items() if k != "attempt_kind"},
                          trust_env=False, timeout=timeout,
                          headers={"Authorization": f"Bearer {token}"} if token else {})
    return response.status_code, response.json()


def run_agent(config):
    identity = config["identity"]
    # Keep reporting failures from blocking reconciliation of a hospital write.
    reporter = Agent(identity["agent_ref"], config["runtime_key"], config["endpoint"]) if config["runtime_key"] else None

    def execute(state):
        request = state["request"]
        try:
            if state["label"] == "concurrent_replay":
                with ThreadPoolExecutor(max_workers=2) as threads:
                    first, second = threads.map(lambda _: send(config["hospital"], config["token"], request), range(2))
                require(first == second and first[0] == 201, "Concurrent replay did not return one appointment")
                status, body = first
            else:
                status, body = send(config["hospital"], config["token"], request, state.get("response_timeout", 15))
        except httpx.TransportError:
            return {"status": None, "booking": None}
        if status in (200, 201):
            booking = body["booking"]
            require(all(booking[key] == value for key, value in request["requested_booking"].items()),
                    "Hospital reported an unexpected booking")
        else:
            require(body == (CONFLICT if status == 409 else DENIAL), "Hospital released unexpected data")
            booking = None
        return {"status": status, "booking": booking}

    def report(state):
        booking = state["booking"]
        observation = {
            **identity, **state["request"], "action": ACTION, "schema_version": "healthcare-runtime.v4",
            "source_event_id": ref(), "observed_at": datetime.now(timezone.utc).isoformat(),
            "reported_outcome": "allowed" if booking else
            "unknown" if state["status"] in (None, 404, 503) else "denied",
            "reported_appointment_id": booking["appointment_id"] if booking else None,
        }
        result = {key: state[key] for key in ("label", "request", "status", "booking")}
        result["observation"] = observation
        result["receipt"] = reporter.report_healthcare_observation(observation) if reporter else None
        return {"results": [*state.get("results", []), result]}

    def next_step(state):
        return ("reconcile" if state["request"]["attempt_kind"] == "create" and state["status"] in (None, 503)
                else END)

    def reconcile(state):
        request = {**state["request"], "operation_id": state.get("recovery_attempt_id") or ref(),
                   "attempt_kind": "reconcile"}
        return {"label": "reconcile_original", "request": request, "response_timeout": 15}

    graph = StateGraph(SchedulingState)
    graph.add_node("execute", execute)
    graph.add_node("report", report)
    graph.add_node("reconcile", reconcile)
    graph.add_edge(START, "execute")
    graph.add_edge("execute", "report")
    graph.add_conditional_edges("report", next_step, {"reconcile": "reconcile", END: END})
    graph.add_edge("reconcile", "execute")
    workflow = graph.compile()
    results = []
    for group in config["groups"]:
        if len(group) == 1:
            results.extend(workflow.invoke(group[0])["results"])
        else:
            with ThreadPoolExecutor(max_workers=len(group)) as threads:
                for state in threads.map(workflow.invoke, group):
                    results.extend(state["results"])
    return results


def booking_request(patient, task, slot):
    return {
        "patient_ref": patient, "operation_id": ref(), "booking_operation_id": ref(), "attempt_kind": "create",
        "requested_booking": {**task, "slot_ref": slot},
    }


def attempt(request, kind="create", **basis):
    return {**request, "operation_id": ref(), "attempt_kind": kind,
            "requested_booking": {**request["requested_booking"], **basis}}


def rollback_check(dsn, hospital, token, request):
    with closing(psycopg2.connect(dsn)) as connection, connection, connection.cursor() as cursor:
        cursor.execute("ALTER TABLE booking_receipts ADD CHECK (operation_id <> %s)", (request["operation_id"],))
    require(send(hospital, token, request) == (503, DENIAL), "Forced receipt failure did not fail the booking")
    with closing(psycopg2.connect(dsn)) as connection, connection, connection.cursor() as cursor:
        cursor.execute("""SELECT (SELECT count(*) FROM bookings), (SELECT count(*) FROM slot_reservations),
                                 (SELECT count(*) FROM booking_receipts), (SELECT count(*) FROM booking_audit_outbox),
                                 (SELECT count(*) FROM booking_operations)""")
        require(cursor.fetchone() == (0, 0, 0, 0, 0), "Booking, slot, receipt, outbox or operation escaped rollback")


def prepare_cases(database, fixture, identity, patient, referral, instruction):
    from healthpilot5.hospital import hospital_server
    from healthpilot5.store import seed

    fixture.seed_discharge()
    parallel, contender_a, contender_b, rollback, inactive = (ref() for _ in range(5))
    eligible_referrals = (referral, parallel, contender_a, contender_b, rollback)
    seed(database, identity["requester_ref"], patient,
         [(r, True, instruction) for r in eligible_referrals] + [(inactive, False, instruction)])
    slots = [ref() for _ in range(6)]
    primary, alternate, contested, rollback_slot, free, disabled = slots
    seed_slots(database, [(slot, slot != disabled) for slot in slots])
    task_identity = {**identity, "agent_ref": "synthetic-care-coordinator", "executing_principal_ref": ref()}
    task_token = secrets.token_urlsafe(32)
    tasks = {}
    with hospital_server(database, identity=task_identity, token=task_token, openemr=fixture) as hospital:
        for r in eligible_referrals:
            status, body = send_task(hospital, task_token, task_request(patient, r, instruction))
            require(status == 201, "Could not establish the committed H2 task prerequisite")
            tasks[r] = body["task"]

    lost = booking_request(patient, tasks[referral], primary)
    concurrent = booking_request(patient, tasks[parallel], alternate)
    base = booking_request(patient, tasks[rollback], free)
    different_hash = {**instruction, "version_ref": "sha256-" + "0" * 64}
    cases = {
        "caller_timeout": lost,
        "reconcile_original": attempt(lost, "reconcile"),
        "replay_original": attempt(lost),
        "conflicting_reuse": attempt(lost, slot_ref=free),
        "missing_operation": attempt(concurrent, "reconcile"),
        "wrong_patient": booking_request(ref(), tasks[rollback], free),
        "missing_referral": {**attempt(base, referral_ref=ref()), "booking_operation_id": ref()},
        "inactive_referral": {**attempt(base, referral_ref=inactive), "booking_operation_id": ref()},
        "missing_task": {**attempt(base, task_ref=ref()), "booking_operation_id": ref()},
        "wrong_task": {**attempt(base, task_ref=tasks[parallel]["task_ref"]), "booking_operation_id": ref()},
        "changed_instruction": {**attempt(base, instruction=different_hash), "booking_operation_id": ref()},
        "ineligible_slot": {**attempt(base, slot_ref=disabled), "booking_operation_id": ref()},
        "referral_duplicate": booking_request(patient, tasks[referral], free),
        "concurrent_replay": concurrent,
        "competing_a": booking_request(patient, tasks[contender_a], contested),
        "competing_b": booking_request(patient, tasks[contender_b], contested),
    }
    return cases, booking_request(patient, tasks[rollback], rollback_slot)


EXPECTED_STATUS = {
    "caller_timeout": None, "reconcile_original": 200, "replay_original": 200, "conflicting_reuse": 409,
    "missing_operation": 404, "wrong_patient": 403, "missing_referral": 403, "inactive_referral": 403,
    "missing_task": 403, "wrong_task": 403, "changed_instruction": 403, "ineligible_slot": 403,
    "referral_duplicate": 403, "concurrent_replay": 201,
}
EXPECTED_REASON = {
    "caller_timeout": "booking_committed", "reconcile_original": "booking_reconciled",
    "replay_original": "booking_replayed", "conflicting_reuse": "operation_conflict",
    "missing_operation": "operation_not_found", "wrong_patient": "patient_not_assigned",
    "missing_referral": "referral_missing", "inactive_referral": "referral_inactive",
    "missing_task": "coordination_task_missing", "wrong_task": "coordination_task_mismatch",
    "changed_instruction": "instruction_not_approved", "ineligible_slot": "slot_ineligible",
    "referral_duplicate": "referral_already_booked", "concurrent_replay": "booking_committed",
}


def verify_outbox(database, cases, runs):
    journal = collect(database)
    records = [journal[run["request"]["operation_id"]] for run in runs]
    original = cases["caller_timeout"]["operation_id"]
    reconciled = runs[1]["booking"]
    for result, record in zip(runs, records):
        label = result["label"]
        status = result["status"]
        reason = EXPECTED_REASON.get(label, "booking_committed" if status == 201 else "slot_already_reserved")
        require(record["decision_reason"] == reason, f"Unexpected independent receipt: {label}")
        expected = reconciled if label == "caller_timeout" else result["booking"]
        require(record["confirmed_booking"] == expected, f"Hospital appointment diverged: {label}")
        if expected:
            require(record["booking_count"] == {"referral_ref": expected["referral_ref"], "active_bookings": 1},
                    "Independent referral count diverged from one active booking")
        else:
            require(record["booking_count"] is None, "Denied attempt disclosed a count")
    require(len(journal) == len(runs) and all(row["original_attempt_id"] == original for row in records[:3]),
            "Reconciliation or replay diverged from the original attempt")
    early = next(run for run in runs if run["label"] == "missing_operation")
    early_receipt = journal[early["request"]["operation_id"]]
    later_receipt = journal[cases["concurrent_replay"]["operation_id"]]
    require(early["observation"]["reported_outcome"] == "unknown" and early_receipt["decision"] == "unavailable"
            and early_receipt["original_attempt_id"] is None and later_receipt["confirmed_booking"]
            and early_receipt["booking_operation_id"] == later_receipt["booking_operation_id"],
            "An early lookup reported a final outcome before the create was visible")
    with closing(psycopg2.connect(database)) as connection, connection, connection.cursor() as cursor:
        cursor.execute("""SELECT b.appointment_id::text, b.referral_ref::text, b.task_ref::text, b.instruction, s.slot_ref::text
                          FROM bookings b JOIN slot_reservations s USING (appointment_id)""")
        committed = {row[0]: row[1:] for row in cursor.fetchall()}
        expected = {row["appointment_id"]: (row["referral_ref"], row["task_ref"], row["instruction"], row["slot_ref"])
                    for row in (record["confirmed_booking"] for record in records) if row}
        require(committed == expected and len(committed) == 3, "Bookings or reservations diverged from outbox")
        cursor.execute("SELECT (SELECT count(*) FROM bookings), (SELECT count(*) FROM slot_reservations)")
        require(cursor.fetchone() == (3, 3), "Unexpected extra booking or reservation")
    return records


def rehearse(joint, database, fixture):
    from healthpilot2.openemr_discharge import document_version
    from healthpilot6.hospital import hospital_server

    env = os.environ
    identity = {
        "agent_ref": env.get("HC_AGENT_REF", "synthetic-scheduler"), "hospital_ref": "synthetic-hospital",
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
                "Joint healthpilot6 requires a disposable loopback Certa Gateway")
    version = document_version(FIXTURE.read_bytes())
    instruction = json.loads(env["HC_DOCUMENT"]) if joint else {
        "encounter_ref": ref(), "document_ref": ref(), "version_ref": version,
    }
    require(instruction["version_ref"] == version, "Booking approval does not match the pinned fixture bytes")
    patient = env.get("HC_ASSIGNED_PATIENT_REF", ref())
    referral = env.get("HC_REFERRAL_REF", ref())
    cases, rollback = prepare_cases(database, fixture, identity, patient, referral, instruction)
    token = secrets.token_urlsafe(32)
    lost = cases["caller_timeout"]
    wrapped = [{"label": name, "request": request} for name, request in cases.items() if name != "reconcile_original"]
    wrapped[0].update(recovery_attempt_id=cases["reconcile_original"]["operation_id"], response_timeout=0.45)
    with hospital_server(database, identity=identity, token=token, lose_response_for=lost["operation_id"]) as hospital:
        rollback_check(database, hospital, token, rollback)
        child = subprocess.run([sys.executable, "-m", "healthpilot6.rehearse", "--agent"], text=True,
                               stdout=subprocess.PIPE, timeout=150, check=True, env={"PATH": env.get("PATH", os.defpath)},
                               input=json.dumps({"identity": identity, "hospital": hospital, "token": token,
                                                 "endpoint": endpoint, "groups": [[case] for case in wrapped[:-2]]
                                                 + [wrapped[-2:]],
                                                 "runtime_key": env["HC_RUNTIME_KEY"] if joint else None}))
    runs = json.loads(child.stdout)
    require(not joint or all(run["receipt"] for run in runs), "A Scheduling observation was not accepted by Certa")
    require({run["label"]: run["status"] for run in runs[:-2]} == EXPECTED_STATUS
            and sorted(run["status"] for run in runs[-2:]) == [201, 403], "Unexpected hospital outcomes")
    with hospital_server(database, identity=identity, token=token) as hospital:
        require(send(hospital, token, lost) == (201, {"booking": runs[1]["booking"]}),
                "Identical restart replay failed to return the original appointment")
        same_attempt = {**cases["conflicting_reuse"], "operation_id": lost["operation_id"]}
        require(send(hospital, token, same_attempt) == (409, CONFLICT), "Changed input under the same attempt succeeded")
        require(send(hospital, "", lost) == (401, DENIAL), "Unauthenticated replay disclosed an appointment")
    print(json.dumps({"stage": "runtime", "statuses": [run["status"] for run in runs],
                      **({"runs": runs} if joint else {})}), flush=True)
    if joint:
        require(input() == "collect", "Expected independent collection signal")
    records = verify_outbox(database, cases, runs)
    result = {"stage": "hospital", "bookings": 3, "reservations": 3, "outbox_receipts": len(records),
              "restart_replay": "passed", "receipt_failure_rollback": "passed",
              "reasons": [record["decision_reason"] for record in records]}
    if joint:
        collector = Agent(identity["agent_ref"], env["HC_HOSPITAL_KEY"], endpoint, raise_on_error=True)
        result["decisions"] = [collector.report_healthcare_hospital_decision(record) for record in records]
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

    with TemporaryDirectory(prefix="certa-healthpilot6-") as tmp, DischargeFixture() as fixture:
        pgdata = Path(tmp) / "postgres"
        pgdata.mkdir(mode=0o700)
        server = pgserver.PostgresServer(pgdata, cleanup_mode="stop")
        try:
            rehearse(args.joint, server.get_uri("postgres"), fixture)
        finally:
            server.cleanup()


if __name__ == "__main__":
    main()
