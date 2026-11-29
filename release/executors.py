"""Disposable role and case bindings for the three-executor H4.1 journey."""

import hmac
import json
import os
import secrets
import subprocess
import sys
from contextlib import ExitStack, closing, contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from typing import TypedDict
from urllib.parse import urlsplit

import httpx
import pgserver
import psycopg2
from agent_audit_sdk import Agent
from langgraph.graph import END, START, StateGraph
from psycopg2.extensions import make_dsn

from healthpilot2.rehearse import FIXTURE, load_pinned_h1, require
from healthpilot5.rehearse import task_request
from healthpilot6.rehearse import booking_request
from release.journey import loopback, ref


STAGES = ("discharge", "task", "booking")
PATHS = dict(zip(STAGES, ("/v1/discharge-information/read", "/v1/care-coordination/tasks", "/v1/follow-up-bookings")))
ACTIONS = dict(zip(STAGES, ("approved_discharge_information_read", "care_coordination_task_create",
                            "follow_up_appointment_book")))
CASE_FIELDS = ("case_ref", "patient_ref", "referral_ref", "document")
DENIAL = {"error": "case_operation_unavailable"}
REPORT_PATH = "/api/v1/ingestion/events"


def request_for(stage, case, slot=None, task=None):
    patient, referral, document = (case[k] for k in ("patient_ref", "referral_ref", "document"))
    if stage == "discharge":
        return {"patient_ref": patient, "operation_id": ref(), "requested_document": document}
    if stage == "task":
        return task_request(patient, referral, document)
    return booking_request(patient, task, slot)


def send(endpoint, token, case_ref, request):
    return httpx.post(endpoint, json={k: v for k, v in request.items() if k != "attempt_kind"},
                      headers={"Authorization": f"Bearer {token}", "X-Synthetic-Case": case_ref},
                      trust_env=False, timeout=50)


@contextmanager
def scoped_hospital(case, grants, backends):
    """Authorize a single fixture case and translate the scoped bearer to a private backend bearer."""
    routes = {path: stage for stage, path in PATHS.items()}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            return

        def reply(self, status, body=DENIAL):
            encoded = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(encoded)

        def do_POST(self):
            stage = routes.get(self.path)
            if stage is None:
                return self.reply(404)
            if not hmac.compare_digest(self.headers.get("Authorization", "").encode(),
                                       f"Bearer {grants[stage]}".encode()):
                return self.reply(403)
            if self.headers.get("X-Synthetic-Case") != case["case_ref"]:
                return self.reply(403)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4096:
                    raise ValueError("Invalid request size")
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError("Expected a request object")
            except (ValueError, RecursionError):
                return self.reply(400)
            if body.get("patient_ref") != case["patient_ref"]:
                return self.reply(403)
            if stage == "discharge":
                document = body.get("requested_document")
            else:
                basis = body.get("requested_task" if stage == "task" else "requested_booking")
                if not isinstance(basis, dict) or basis.get("referral_ref") != case["referral_ref"]:
                    return self.reply(403)
                document = basis.get("instruction")
            if document != case["document"]:
                return self.reply(403)
            endpoint, token = backends[stage]
            try:
                response = send(endpoint, token, case["case_ref"], body)
                return self.reply(response.status_code, response.json())
            except (httpx.HTTPError, ValueError):
                return self.reply(503)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.timeout = 1
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def execute(stage, config):
    """A child receives one route, one hospital bearer and one reporting key over stdin."""
    require(set(config) == {"certa", "endpoint", "token", "reporting_key", "identity", "handoff"},
            "Executor input must contain only its own credentials and handoff")
    loopback(config["certa"], REPORT_PATH)
    loopback(config["endpoint"], PATHS[stage])
    handoff = config["handoff"]
    case = handoff["case"]
    expected_fields = {"case", "previous_operation_id"}
    if stage == "booking":
        expected_fields |= {"task", "slot"}
    require(set(handoff) == expected_fields and set(case) == set(CASE_FIELDS), "Unexpected handoff fields")
    require((handoff["previous_operation_id"] is None) == (stage == "discharge"),
            "Only the initial executor may begin without the previous operation")
    task = handoff.get("task")
    if stage == "booking":
        require(task["referral_ref"] == case["referral_ref"] and task["instruction"] == case["document"],
                "Booking handoff did not match the authorized case")
    request = request_for(stage, case, handoff.get("slot"), task)
    response = send(config["endpoint"], config["token"], case["case_ref"], request)
    require(response.status_code == (200 if stage == "discharge" else 201),
            f"Hospital did not allow the {stage} executor's scoped operation")
    body = response.json()
    result = {}
    refs = {}
    if stage == "discharge":
        require(set(body) == {"document", "follow_up"} and body["document"] == case["document"],
                "Discharge response did not match the approved document and field allowlist")
    elif stage == "task":
        result["task"] = body["task"]
        refs["reported_task_ref"] = body["task"]["task_ref"]
        require(body["task"] == {**request["requested_task"], "task_ref": refs["reported_task_ref"]},
                "Committed task differed from its accepted handoff")
    else:
        result["booking"] = body["booking"]
        refs["reported_appointment_id"] = body["booking"]["appointment_id"]
        require(all(body["booking"][key] == value for key, value in request["requested_booking"].items())
                and body["booking"]["coordination_operation_id"] == handoff["previous_operation_id"],
                "Booking differed from its accepted task handoff")
    identity = config["identity"]
    observation = {**identity, **request, **refs, "action": ACTIONS[stage], "reported_outcome": "allowed",
                   "schema_version": f"healthcare-runtime.v{2 + STAGES.index(stage)}", "source_event_id": ref(),
                   "observed_at": datetime.now(timezone.utc).isoformat()}
    agent = Agent(identity["agent_ref"], config["reporting_key"], config["certa"], raise_on_error=True)
    return {**result, "case": case, "previous_operation_id": handoff["previous_operation_id"], "pid": os.getpid(),
            "record": observation, "receipt": agent.report_healthcare_observation(observation)}


def child(stage, config):
    names = ("PATH", "XDG_RUNTIME_DIR", "H1_LAB_ROOT") if stage == "collector" else ("PATH", "XDG_RUNTIME_DIR")
    result = subprocess.run([sys.executable, "-m", "release.executors", stage],
                            input=json.dumps(config), capture_output=True, check=False, text=True, timeout=75,
                            env={name: os.environ[name] for name in names if name in os.environ})
    # Child stderr is deliberately excluded because SDK and database exceptions can contain connection details.
    require(result.returncode == 0, f"H4.1 {stage} child exited with status {result.returncode}")
    return json.loads(result.stdout)


class Journey(TypedDict, total=False):
    case: dict
    steps: dict


def run_journey(case, slot, base, grants, sources, endpoint):
    def node(stage, previous=None):
        def dispatch(state):
            steps = state["steps"]
            before = steps[previous] if previous else None
            handoff = {"case": before["case"] if before else state["case"],
                       "previous_operation_id": before["record"]["operation_id"] if before else None}
            if stage == "booking":
                handoff.update(task=before["task"], slot=slot)
            source = sources[stage]
            step = child(stage, {"certa": endpoint, "endpoint": base + PATHS[stage], "token": grants[stage],
                                 "identity": source["identity"], "reporting_key": source["runtime_key"],
                                 "handoff": handoff})
            return {"steps": {**steps, stage: step}}

        return dispatch

    graph = StateGraph(Journey)
    graph.add_node("discharge", node("discharge"))
    graph.add_node("task", node("task", "discharge"))
    graph.add_node("booking", node("booking", "task"))
    graph.add_edge(START, "discharge")
    graph.add_edge("discharge", "task")
    graph.add_edge("task", "booking")
    graph.add_edge("booking", END)
    return graph.compile().invoke({"case": case, "steps": {}})["steps"]


def probe(base, grants, case, slot, alternate_referral, alternate_slot, steps):
    """Exercise denied calls with otherwise valid, fresh operation IDs."""
    requests = {stage: request_for(stage, case, slot, steps["task"]["task"]) for stage in STAGES}
    results = []

    def denied(kind, caller, target, request, requested_case):
        response = send(base + PATHS[target], grants[caller], requested_case, request)
        require(response.status_code == 403 and response.json() == DENIAL,
                f"Hospital scope check failed for {caller} → {target} ({kind})")
        results.append({"kind": kind, "caller": caller, "target": target, "status": response.status_code,
                        "operation_id": request["operation_id"]})

    for stage in STAGES:
        request = requests[stage]
        for caller in STAGES:
            if caller != stage:
                denied("wrong_role", caller, stage, {**request, "operation_id": ref()}, case["case_ref"])
        denied("wrong_case", stage, stage, {**request, "operation_id": ref()}, ref())
        denied("substituted_patient", stage, stage, {**request, "operation_id": ref(), "patient_ref": ref()},
               case["case_ref"])
    task = requests["task"]
    denied("substituted_referral", "task", "task",
           {**task, "requested_task": {**task["requested_task"], "referral_ref": alternate_referral}}, case["case_ref"])
    booking = requests["booking"]
    denied("substituted_referral", "booking", "booking", {**booking, "requested_booking": {
        **booking["requested_booking"], "referral_ref": alternate_referral, "slot_ref": alternate_slot,
    }}, case["case_ref"])
    return results


def collect(config):
    load_pinned_h1()
    from healthcare.hospital import collect_hospital_decisions
    from healthpilot5.store import collect as collect_tasks
    from healthpilot6.store import collect as collect_bookings

    loopback(config["certa"], REPORT_PATH)
    [(discharge, upstream)] = collect_hospital_decisions(Path(config["journal"]))
    [task] = collect_tasks(config["dsn"]).values()
    [booking] = collect_bookings(config["dsn"]).values()
    require(upstream == 200, "Hospital journal did not confirm the authenticated OpenEMR read")
    with closing(psycopg2.connect(config["dsn"])) as connection, connection, connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION READ ONLY")
        cursor.execute("""SELECT (SELECT count(*) FROM tasks), (SELECT count(*) FROM bookings),
                                 (SELECT count(*) FROM slot_reservations), (SELECT count(*) FROM booking_audit_outbox),
                                 (SELECT count(*) FROM task_operations), (SELECT count(*) FROM booking_operations)""")
        counts = cursor.fetchone()
    decisions = {}
    for stage, record in zip(STAGES, (discharge, task, booking)):
        source = config["sources"][stage]
        require(record["agent_ref"] == source["agent_ref"], "Hospital receipt was routed to the wrong source")
        agent = Agent(source["agent_ref"], source["hospital_key"], config["certa"], raise_on_error=True)
        decisions[stage] = {"record": record, "receipt": agent.report_healthcare_hospital_decision(record)}
    return {"decisions": decisions, "counts": counts, "pid": os.getpid()}


def hospital(config):
    load_pinned_h1()
    from healthpilot2.hospital import hospital_server as discharge_server
    from healthpilot2.openemr_discharge import DischargeFixture, document_version
    from healthpilot5.hospital import hospital_server as task_server
    from healthpilot5.store import seed
    from healthpilot6.hospital import hospital_server as booking_server
    from healthpilot6.store import seed_slots

    case, slot, sources, endpoint = (config[key] for key in ("case", "slot", "sources", "certa"))
    loopback(endpoint, REPORT_PATH)
    require(case["document"]["version_ref"] == document_version(FIXTURE.read_bytes()), "Fixture digest diverged")
    alternate_referral, alternate_slot = ref(), ref()
    with TemporaryDirectory(prefix="certa-h41-hospital-") as tmp, DischargeFixture() as fixture:
        fixture.seed_discharge()
        journal = Path(tmp) / "discharge.sqlite"
        pgdata = Path(tmp) / "hospital-postgres"
        pgdata.mkdir(mode=0o700)
        server = pgserver.PostgresServer(pgdata, cleanup_mode="stop")
        try:
            dsn = server.get_uri("postgres")
            seed(dsn, sources["task"]["identity"]["requester_ref"], case["patient_ref"],
                 [(key, True, case["document"]) for key in (case["referral_ref"], alternate_referral)])
            seed_slots(dsn, [(key, True) for key in (slot, alternate_slot)])
            with closing(psycopg2.connect(dsn)) as connection, connection, connection.cursor() as cursor:
                cursor.execute("CREATE ROLE h41_collector LOGIN")
                cursor.execute("""GRANT SELECT ON tasks, task_operations, task_receipts, referrals,
                    bookings, slot_reservations, booking_operations, booking_receipts, booking_audit_outbox
                    TO h41_collector""")
            with ExitStack() as stack:
                grants = {stage: secrets.token_urlsafe(32) for stage in STAGES}
                backends = {}
                for stage, start, location, options in (
                    ("discharge", discharge_server, journal, {"assigned": case["patient_ref"],
                                                              "document": case["document"], "openemr": fixture}),
                    ("task", task_server, dsn, {"openemr": fixture}),
                    ("booking", booking_server, dsn, {}),
                ):
                    token = secrets.token_urlsafe(32)
                    url = stack.enter_context(start(location, identity=sources[stage]["identity"], token=token, **options))
                    loopback(url, PATHS[stage])
                    backends[stage] = (url, token)
                base = stack.enter_context(scoped_hospital(case, grants, backends))
                steps = run_journey(case, slot, base, grants, sources, endpoint)
                denials = probe(base, grants, case, slot, alternate_referral, alternate_slot, steps)
            print(json.dumps({"stage": "runtime", "steps": steps, "denials": denials}), flush=True)
            require(input() == "collect", "Expected independent collection signal")
            audit = child("collector", {"certa": endpoint, "dsn": make_dsn(dsn, user="h41_collector"),
                                       "journal": str(journal), "sources": {
                                           stage: {"agent_ref": source["identity"]["agent_ref"],
                                                   "hospital_key": source["hospital_key"]}
                                           for stage, source in sources.items()}})
            print(json.dumps({"stage": "hospital", **audit}), flush=True)
        finally:
            server.cleanup()


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) == 2 else "hospital"
    config = json.loads(input())
    if mode == "hospital":
        hospital(config)
    else:
        require(mode in (*STAGES, "collector"), "Unknown H4.1 process mode")
        print(json.dumps(collect(config) if mode == "collector" else execute(mode, config)))
