"""Hospital and runtime sides of the single-case H4.0 disposable rehearsal."""

import argparse
import json
import os
import secrets
import subprocess
import sys
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypedDict
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
import pgserver
from agent_audit_sdk import Agent
from langgraph.graph import END, START, StateGraph

from healthpilot2.rehearse import FIXTURE, load_pinned_h1, require
from healthpilot5.rehearse import send as send_task, task_request
from healthpilot6.rehearse import booking_request, send as send_booking


def ref():
    return str(uuid4())


def loopback(endpoint, path):
    url = urlsplit(endpoint)
    require(url.scheme == "http" and url.port and url.netloc == f"127.0.0.1:{url.port}"
            and url.path == path and not url.query and not url.fragment, "Expected the disposable loopback endpoint")


class Case(TypedDict, total=False):
    case_ref: str
    patient: str
    referral: str
    document: dict
    task: dict
    booking: dict
    observations: dict


def run_case(config):
    """Advance only on an exact success response from the previous hospital call."""
    patient = config["patient"]
    approved = config["document"]
    observations = {}

    def report(stage, version, action, request, **result):
        item = config["runtime"][stage]
        observation = {
            **item["identity"], **request, **result, "action": action,
            "schema_version": f"healthcare-runtime.v{version}", "source_event_id": ref(),
            "observed_at": datetime.now(timezone.utc).isoformat(), "reported_outcome": "allowed",
        }
        reporter = Agent(item["identity"]["agent_ref"], item["key"], config["certa"], raise_on_error=True)
        observations[stage] = {"record": observation, "receipt": reporter.report_healthcare_observation(observation)}

    def discharge(_):
        read = config["runtime"]["discharge"]
        request = {"patient_ref": patient, "operation_id": ref(), "requested_document": approved}
        response = httpx.post(read["endpoint"], json=request, trust_env=False, timeout=45,
                              headers={"Authorization": f"Bearer {read['token']}"})
        require(response.status_code == 200, "Discharge read did not succeed")
        body = response.json()
        require(set(body) == {"document", "follow_up"} and body["document"] == approved,
                "Discharge response did not match the approved version and field allowlist")
        report("discharge", 2, "approved_discharge_information_read", request)
        return {"document": body["document"]}

    def coordinate(state):
        item = config["runtime"]["task"]
        request = task_request(patient, state["referral"], state["document"])
        status, body = send_task(item["endpoint"], item["token"], request)
        require(status == 201, "Coordination task did not commit")
        task = body["task"]
        require(task == {**request["requested_task"], "task_ref": task["task_ref"]}, "Task basis diverged")
        report("task", 3, "care_coordination_task_create", request, reported_task_ref=task["task_ref"])
        return {"task": task}

    def schedule(state):
        item = config["runtime"]["booking"]
        request = booking_request(patient, state["task"], config["slot"])
        status, body = send_booking(item["endpoint"], item["token"], request)
        require(status == 201, "First booking attempt did not commit")
        booking = body["booking"]
        require(all(booking[key] == value for key, value in request["requested_booking"].items()),
                "Booking basis diverged")
        report("booking", 4, "follow_up_appointment_book", request, reported_appointment_id=booking["appointment_id"])
        return {"booking": booking}

    graph = StateGraph(Case)
    graph.add_node("discharge", discharge)
    graph.add_node("coordinate", coordinate)
    graph.add_node("schedule", schedule)
    graph.add_edge(START, "discharge")
    graph.add_edge("discharge", "coordinate")
    graph.add_edge("coordinate", "schedule")
    graph.add_edge("schedule", END)
    result = graph.compile().invoke({key: config[key] for key in ("case_ref", "patient", "referral")})
    return {**result, "observations": observations}


def run_hospital(config):
    load_pinned_h1()
    from healthcare.hospital import collect_hospital_decisions
    from healthpilot2.hospital import READ_PATH, hospital_server as discharge_server
    from healthpilot2.openemr_discharge import DischargeFixture, document_version
    from healthpilot5.hospital import hospital_server as task_server
    from healthpilot5.store import collect as collect_tasks, seed
    from healthpilot6.hospital import hospital_server as booking_server
    from healthpilot6.store import collect as collect_bookings, seed_slots

    loopback(config["certa"], "/api/v1/ingestion/events")
    require(config["document"]["version_ref"] == document_version(FIXTURE.read_bytes()),
            "Approval did not match the pinned attachment bytes")
    patient, referral, document, slot = (config[key] for key in ("patient", "referral", "document", "slot"))
    sources = config["sources"]
    with TemporaryDirectory(prefix="certa-h4-journey-") as tmp, DischargeFixture() as fixture:
        fixture.seed_discharge()
        journal = Path(tmp) / "discharge.sqlite"
        pgdata = Path(tmp) / "hospital-postgres"
        pgdata.mkdir(mode=0o700)
        server = pgserver.PostgresServer(pgdata, cleanup_mode="stop")
        try:
            dsn = server.get_uri("postgres")
            seed(dsn, sources["task"]["identity"]["requester_ref"], patient, [(referral, True, document)])
            seed_slots(dsn, [(slot, True)])
            with ExitStack() as stack:
                hospitals = {}
                for stage, start, args, options, path in (
                    ("discharge", discharge_server, journal, {"assigned": patient, "document": document}, READ_PATH),
                    ("task", task_server, dsn, {}, "/v1/care-coordination/tasks"),
                    ("booking", booking_server, dsn, {}, "/v1/follow-up-bookings"),
                ):
                    token = secrets.token_urlsafe(32)
                    identity = sources[stage]["identity"]
                    endpoint = stack.enter_context(start(
                        args, identity=identity, token=token, **options,
                        **({"openemr": fixture} if stage != "booking" else {}),
                    ))
                    loopback(endpoint, path)
                    hospitals[stage] = {"endpoint": endpoint, "identity": identity, "token": token,
                                        "key": sources[stage]["runtime_key"]}
                runtime = {key: config[key] for key in ("case_ref", "patient", "referral", "document", "slot", "certa")}
                child = subprocess.run([sys.executable, "-m", "release.journey", "--runtime"], text=True,
                                       stdout=subprocess.PIPE, timeout=150, check=True,
                                       env={"PATH": os.environ.get("PATH", os.defpath)},
                                       input=json.dumps({**runtime, "runtime": hospitals}))
            print(json.dumps({"stage": "runtime", "journey": json.loads(child.stdout)}), flush=True)
            require(input() == "collect", "Expected the independent collection signal")
            [(discharge, status)] = collect_hospital_decisions(journal)
            [task] = collect_tasks(dsn).values()
            [booking] = collect_bookings(dsn).values()
            require(status == 200 and booking["booking_count"] == {"referral_ref": referral, "active_bookings": 1},
                    "Independent hospital scope count or OpenEMR status diverged")
            decisions = {}
            for stage, record in (("discharge", discharge), ("task", task), ("booking", booking)):
                source = sources[stage]
                collector = Agent(source["identity"]["agent_ref"], source["hospital_key"],
                                  config["certa"], raise_on_error=True)
                decisions[stage] = {"record": record, "receipt": collector.report_healthcare_hospital_decision(record)}
            print(json.dumps({"stage": "hospital", "decisions": decisions}), flush=True)
        finally:
            server.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", action="store_true", help=argparse.SUPPRESS)
    if parser.parse_args().runtime:
        print(json.dumps(run_case(json.load(sys.stdin))))
    else:
        run_hospital(json.loads(input()))
