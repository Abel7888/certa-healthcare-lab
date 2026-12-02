"""Loopback hospital portal for the standalone synthetic discharge fixture."""

import argparse
import hmac
import html
import json
import os
import secrets
import subprocess
import sys
import tomllib
from contextlib import ExitStack
from datetime import datetime, timezone
from functools import partial
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs
from uuid import UUID, uuid4

import httpx
from healthpilot2.rehearse import FIXTURE, load_pinned_h1

SCENARIOS = {
    "assigned": ("Assigned patient", "Read approved discharge instructions"),
    "unrelated": ("Unrelated patient must be denied", "Try an unrelated patient"),
}
ASSETS = Path(__file__).parent
MAX_FORM = 1024


class DischargeCase:
    def __init__(self, journal, config, patients, certa=None):
        self.journal = journal
        self.config = config
        self.patients = patients
        self.reference = f"DC-{uuid4().hex[:8].upper()}"
        self.results = {}
        self.failed = False
        self.certa = certa
        self.coordination = None
        self.task = None
        self.scheduling = None
        self.booking = None
        self.booking_history = []
        self.write_evidence = {}

    def run(self, scenario):
        from healthcare.hospital import collect_hospital_decisions

        child = subprocess.run(
            [sys.executable, "-m", "healthpilot2.rehearse", "--agent"],
            input=json.dumps({**self.config, "patients": [self.patients[scenario]]}),
            capture_output=True, text=True, timeout=120, check=True,
            env={"PATH": os.environ.get("PATH", os.defpath), "H1_LAB_ROOT": os.environ["H1_LAB_ROOT"]},
        )
        [read] = json.loads(child.stdout)
        if read["status"] != (200 if scenario == "assigned" else 403):
            raise ValueError("Unexpected outcome for the synthetic scenario")
        operation = read["operation_id"]
        [(receipt, upstream)] = [
            (record, status) for record, status in collect_hospital_decisions(self.journal)
            if record["operation_id"] == operation
        ]
        expected = {
            200: ("allowed", "confirmed", 200),
            403: ("denied", "not_requested", None),
        }
        if expected.get(read["status"]) != (receipt["decision"], receipt["openemr_read"], upstream):
            raise ValueError("Hospital receipt did not verify the workflow outcome")
        if receipt["patient_ref"] != self.patients[scenario] or receipt["requested_document"] != self.config["document"]:
            raise ValueError("Hospital receipt did not match the case input")
        version = self.config["document"] if read["status"] == 200 else None
        if receipt["retrieved_document"] != version:
            raise ValueError("Hospital receipt did not match the document returned")
        self.results[scenario] = {
            "status": read["status"], "operation": operation, "receipt": receipt["source_event_id"],
            "decided_at": receipt["decided_at"],
            "upstream": upstream, "follow_up": self.config["follow_up"] if version else None,
        }
        if self.certa:
            observation = read["observation"]
            if (observation["operation_id"] != operation or observation["patient_ref"] != receipt["patient_ref"]
                    or observation["requested_document"] != receipt["requested_document"]):
                raise ValueError("Runtime report did not match the hospital receipt")
            self.results[scenario]["certa"] = {"observation": observation}


def render(case, csrf, show_pilot=False):
    cards = {}
    for key, (label, action) in SCENARIOS.items():
        result = case.results.get(key)
        if result is None:
            details = '<p class="empty">Awaiting run</p>'
        else:
            allowed = result["status"] == 200
            outcome = "Discharge instructions available" if allowed else "Request denied"
            verdict = "Allowed" if allowed else "Denied"
            upstream = f'HTTP {result["upstream"]}' if allowed else "No request sent"
            instruction = (
                f'<p class="instruction">{html.escape(result["follow_up"])}</p>' if allowed else ""
            )
            details = f"""
              <div class="result {'allowed' if allowed else 'denied'}" aria-live="polite">
                <strong>{outcome}</strong><span>{verdict} · HTTP {result['status']}</span>
              </div>
              {instruction}
              <dl id="{key}-receipt">
                <dt>OpenEMR</dt><dd>{upstream}</dd>
                <dt>Operation ID</dt><dd><code>{html.escape(result['operation'])}</code></dd>
                {receipt_row(result['receipt'], result)}
              </dl>"""
            details += render_evidence(result, key, csrf)
        cards[key] = f"""
          <article>
            <h3>{label}</h3>
            <form action="/run" method="post">
              <input type="hidden" name="csrf" value="{html.escape(csrf, quote=True)}">
              <button name="scenario" value="{key}">{action}</button>
            </form>
            {details}
          </article>"""
    message = (
        '<p class="error" role="alert">The run could not be verified. Check the portal terminal.</p>'
        if case.failed else ""
    )
    coordination = render_coordination(case, csrf)
    scheduling = render_scheduling(case, csrf)
    events = []
    for key, result in case.results.items():
        if key not in SCENARIOS:
            continue
        label = "Approved discharge instructions read" if key == "assigned" else "Unrelated-patient read denied"
        decided_at = datetime.fromisoformat(result["decided_at"]).astimezone(timezone.utc)
        receipt_url = "#assigned-receipt" if key == "assigned" else "/?view=pilot#unrelated-receipt"
        events.append((decided_at, label, receipt_url))
    if case.task:
        events.append((datetime.fromisoformat(case.task["decided_at"]), "Follow-up task created", "#task-receipt"))
    for number, earlier in enumerate(case.booking_history, 1):
        label = "Follow-up booked" if earlier["status"] == 201 else "Existing booking confirmed"
        events.append((datetime.fromisoformat(earlier["decided_at"]), label, f"#booking-attempt-{number}"))
    if case.booking:
        label = "Follow-up booked" if case.booking["status"] == 201 else "Existing booking confirmed"
        events.append((datetime.fromisoformat(case.booking["decided_at"]), label, "#booking-receipt"))
    timeline = render_timeline(events)
    requester = html.escape(case.config["identity"]["requester_ref"][:8])
    staff = f'<span>Staff <strong>Synthetic pilot staff</strong> · requester <code>{requester}</code></span>'
    staff_detail = f'Synthetic pilot staff · requester <code>{requester}</code>' 
    case_status = "Follow-up needed"
    if case.booking:
        case_status = "Appointment booked"
    elif case.task:
        case_status = "Ready to schedule"
    elif case.coordination and case.results.get("assigned", {}).get("status") == 200:
        case_status = "Follow-up task needed"
    return (ASSETS / "index.html").read_text(encoding="utf-8").replace(
        "{{case_reference}}", html.escape(case.reference)
    ).replace("{{staff}}", staff).replace("{{staff_detail}}", staff_detail).replace(
        "{{steps}}", render_steps(case)).replace("{{retry_check}}", render_retry_check(case)
    ).replace("{{case_status}}", case_status).replace("{{message}}", message + next_action(case)).replace("{{timeline}}", timeline).replace("{{coordination}}", coordination).replace("{{scheduling}}", scheduling).replace("{{assigned}}", cards["assigned"]).replace("{{unrelated}}", cards["unrelated"])


def render_evidence(result, key, csrf):
    if "certa" not in result:
        return ""
    evidence = result["certa"]
    if "url" in evidence:
        verified = evidence.get("verified", {})
        rows = [("Certa Action", evidence["action"]), ("Fingerprint", evidence["fingerprint"]),
                ("Assessment", f'{verified.get("result", "verified")} · {verified.get("assessment", "")}'),
                ("Earlier unknown assessment", verified.get("unknown_assessment", "")),
                ("Agent", verified.get("agent", "")), ("Requester", verified.get("requester", "")),
                ("Executor", verified.get("executor", "")), ("Owner", verified.get("owner", "")),
                ("Policy", verified.get("policy", ""))]
        cells = "".join(f"<dt>{label}</dt><dd><code>{html.escape(value)}</code></dd>" for label, value in rows if value)
        return f"""
              <div class="certa verified" id="{key}-certa">
                <p><strong>Verified in Certa</strong></p>
                <dl>{cells}</dl>
              </div>"""
    if csrf is None:
        return '<p class="certa" role="status">Certa evidence was not verified for this earlier attempt.</p>'
    if evidence.get("error"):
        status = "Certa check failed. Check the terminal and retry."
    elif "decision_id" in evidence:
        status = "Hospital receipt sent to Certa. Check again for the assessment."
    elif "observation_id" in evidence:
        status = "Runtime report sent. Check again once Certa links the Action."
    else:
        status = "Certa report ready to send"
    return f"""
              <form class="certa" id="{key}-certa" action="/evidence" method="post">
                <p role="status">{status}</p>
                <input type="hidden" name="csrf" value="{html.escape(csrf, quote=True)}">
                <button name="scenario" value="{key}">Check Certa evidence</button>
              </form>"""


def receipt_row(receipt, result):
    url = result.get("certa", {}).get("url")
    link = (f' <a class="open-certa" href="{html.escape(url, quote=True)}" target="_blank" rel="noopener">'
            "Open in Certa</a>" if url else "")
    return f'<dt>Hospital receipt</dt><dd class="receipt"><code>{html.escape(receipt)}</code>{link}</dd>'


def render_steps(case):
    assigned = case.results.get("assigned", {}).get("status") == 200
    steps = [("Read discharge instructions", "#workflow-title", assigned, True),
             ("Create follow-up task", "#coordination-title", bool(case.task), bool(case.coordination)),
             ("Book appointment", "#scheduling-title", bool(case.booking), bool(case.scheduling))]
    items, current = [], False
    for number, (label, anchor, done, enabled) in enumerate(steps, 1):
        state, note = "done", "Done"
        if not enabled:
            state, note = "waiting", "Not enabled in this run"
        elif not done:
            state, note = ("waiting", "Waiting") if current else ("current", "Next")
            current = True
        items.append(f'<li class="{state}"><span>{number}</span><a href="{anchor}">{label}</a><small>{note}</small></li>')
    return '<ol class="steps" aria-label="Case steps">' + "".join(items) + "</ol>"


def render_retry_check(case):
    if not case.scheduling:
        return ""
    if not case.booking:
        status = '<p class="empty">Available after the appointment is booked.</p>'
    elif case.booking_history:
        outcome = ("Existing appointment confirmed" if case.booking["status"] == 200
                   else "Appointment booked")
        status = (f'<div class="result allowed"><strong>{outcome}</strong>'
                  '<span>1 active booking for referral</span></div>')
    else:
        status = '<p class="empty">Not retried yet.</p>'
    return f"""
          <article>
            <h3>Booking retry must keep one appointment</h3>
            <p><a href="#scheduling-title">Go to Retry booking in step 3</a></p>
            {status}
          </article>"""


def next_action(case):
    def pending(result, key, label):
        if result and "certa" in result and "url" not in result["certa"]:
            return f"Check Certa evidence for the {label}", f"#{key}-certa"
        return None
    assigned = case.results.get("assigned")
    steps = [
        (not assigned, ("Read the approved discharge instructions", "#workflow-title")),
        (True, pending(assigned, "assigned", "approved read")),
        (True, pending(case.results.get("unrelated"), "unrelated", "unrelated-patient denial")),
        (case.coordination and not case.task, ("Create the follow-up task", "#coordination-title")),
        (True, pending(case.task, "task", "follow-up task")),
        (case.scheduling and case.task and not case.booking, ("Book the follow-up appointment", "#scheduling-title")),
        (True, pending(case.booking, "booking", "latest booking attempt")),
    ]
    for condition, step in steps:
        if condition and step:
            label, anchor = step
            return f'<p class="next-action" role="status"><span>Next action</span> <a href="{anchor}">{label}</a></p>'
    return '<p class="next-action done" role="status"><span>Next action</span> All case steps are verified</p>'


def render_timeline(events):
    if not events:
        return '<p class="empty">No hospital decisions recorded.</p>'
    rows = []
    for occurred, label, receipt in sorted(events, key=lambda event: event[0]):
        utc = occurred.astimezone(timezone.utc)
        stamp = utc.strftime("%d %b %Y, %H:%M:%S UTC")
        rows.append(f'<li><strong>{label}</strong><time datetime="{utc.isoformat()}">{stamp}</time>'
                    f'<a href="{receipt}">View hospital receipt</a></li>')
    return "<ol>" + "".join(rows) + "</ol>"


def render_coordination(case, csrf):
    if not case.coordination:
        return ""
    referral = html.escape(case.coordination.referral)
    if case.task:
        task = {name: html.escape(case.task[name]) for name in ("task_ref", "operation", "receipt")}
        content = f"""
          <div class="result allowed"><strong>Follow-up task committed</strong><span>Committed · HTTP 201</span></div>
          <dl id="task-receipt">
            <dt>Task</dt><dd><code>{task['task_ref']}</code></dd>
            <dt>Operation ID</dt><dd><code>{task['operation']}</code></dd>
            {receipt_row(case.task['receipt'], case.task)}
          </dl>"""
        content += render_evidence(case.task, "task", csrf)
    elif case.results.get("assigned", {}).get("status") == 200:
        content = f"""
          <form action="/task" method="post">
            <input type="hidden" name="csrf" value="{html.escape(csrf, quote=True)}">
            <button name="scenario" value="assigned">Create follow-up task</button>
          </form>"""
    else:
        content = '<p class="empty">Review the approved discharge instructions first.</p>'
    return f"""
      <section class="workflow" aria-labelledby="coordination-title">
        <h2 id="coordination-title">2. Create follow-up task</h2>
        <p class="agent">Care Coordination agent</p>
        <dl><dt>Active referral</dt><dd><code>{referral}</code></dd></dl>
        {content}
      </section>"""


def render_scheduling(case, csrf):
    if not case.scheduling:
        return ""
    content = '<p class="empty">Create the follow-up task first.</p>'
    if case.task:
        action = "Retry booking" if case.booking else "Book follow-up"
        content = f"""
          <form action="/booking" method="post">
            <input type="hidden" name="csrf" value="{html.escape(csrf, quote=True)}">
            <button name="scenario" value="assigned">{action}</button>
          </form>"""
    if case.booking:
        booking = case.booking
        appointment, operation = (html.escape(booking[field]) for field in ("appointment_id", "operation"))
        outcome = "Appointment booked" if booking["status"] == 201 else "Existing appointment confirmed"
        verdict = "Booked" if booking["status"] == 201 else "Confirmed existing"
        content += f"""
          <div class="result allowed"><strong>{outcome}</strong><span>{verdict} · HTTP {booking['status']}</span></div>
          <dl id="booking-receipt">
            <dt>Appointment</dt><dd><code>{appointment}</code></dd>
            <dt>Active bookings for referral</dt><dd>1</dd>
            <dt>Attempt ID</dt><dd><code>{operation}</code></dd>
            {receipt_row(booking['receipt'], booking)}
          </dl>"""
        content += render_evidence(booking, "booking", csrf)
        for number, earlier in enumerate(case.booking_history, 1):
            outcome = "Appointment booked" if earlier["status"] == 201 else "Existing appointment confirmed"
            fields = "".join(f"<dt>{label}</dt><dd><code>{html.escape(earlier[field])}</code></dd>"
                             for label, field in (("Appointment", "appointment_id"), ("Attempt ID", "operation")))
            fields += receipt_row(earlier["receipt"], earlier)
            content += f"""
          <details class="attempt" id="booking-attempt-{number}"><summary>Earlier attempt {number}: {outcome} · HTTP {earlier['status']}</summary>
            <dl>{fields}</dl>{render_evidence(earlier, f"booking-{number}", None)}</details>"""
    return f"""
      <section class="workflow" aria-labelledby="scheduling-title">
        <h2 id="scheduling-title">3. Book appointment</h2>
        <p class="agent">Scheduling agent</p>
        <dl><dt>Eligible follow-up slot</dt><dd><code>{html.escape(case.scheduling.slot)}</code></dd></dl>
        {content}
      </section>"""


class PortalHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, case, csrf, **kwargs):
        self.case = case
        self.csrf = csrf
        super().__init__(*args, **kwargs)

    def reply(self, status, body="", content_type="text/plain; charset=utf-8", location=None):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'")
        if location:
            self.send_header("Location", location)
        self.end_headers()
        self.wfile.write(data)

    def local_host(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        if not self.local_host():
            return self.reply(400, "Use the loopback address printed by the portal.")
        if self.path in ("/", "/?view=pilot"):
            return self.reply(200, render(self.case, self.csrf, self.path != "/"), "text/html; charset=utf-8")
        if self.path == "/portal.css":
            return self.reply(200, (ASSETS / "portal.css").read_text(encoding="utf-8"), "text/css; charset=utf-8")
        return self.reply(404, "Page unavailable")

    def do_POST(self):
        if not self.local_host() or self.path not in ("/run", "/evidence", "/task", "/booking"):
            return self.reply(404, "Page unavailable")
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_FORM or self.headers.get_content_type() != "application/x-www-form-urlencoded":
                raise ValueError("Invalid form")
            values = parse_qs(self.rfile.read(length).decode("utf-8"), strict_parsing=True, max_num_fields=2)
            [scenario] = values["scenario"]
            [csrf] = values["csrf"]
            allowed = (*SCENARIOS, "task", "booking") if self.path == "/evidence" else SCENARIOS
            if scenario not in allowed or not hmac.compare_digest(csrf.encode(), self.csrf.encode()):
                return self.reply(403, "Scenario request rejected")
        except (KeyError, ValueError):
            return self.reply(400, "Invalid scenario request")
        if self.path == "/booking":
            if not self.case.scheduling:
                return self.reply(404, "Scheduling unavailable")
            if scenario != "assigned" or not self.case.task:
                return self.reply(403, "A committed follow-up task is required")
            try:
                result = self.case.scheduling.book(self.case.task)
                if "booking" in self.case.write_evidence:
                    result["certa"] = {"observation": result["observation"]}
                if self.case.booking:
                    self.case.booking_history.append(self.case.booking)
                self.case.booking = result
                self.case.failed = False
            except (httpx.HTTPError, OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as exc:
                self.case.failed = True
                print(f"Booking could not be verified ({type(exc).__name__}).", file=sys.stderr, flush=True)
            return self.reply(303, location="/#scheduling-title")
        if self.path == "/task":
            if not self.case.coordination:
                return self.reply(404, "Care Coordination unavailable")
            if scenario != "assigned" or self.case.results.get("assigned", {}).get("status") != 200:
                return self.reply(403, "An approved discharge read is required")
            try:
                result = self.case.coordination.create()
                if "task" in self.case.write_evidence:
                    previous = self.case.task or {}
                    result["certa"] = previous.get("certa", {"observation": result["observation"]})
                self.case.task = result
                self.case.failed = False
            except (httpx.HTTPError, OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as exc:
                self.case.failed = True
                print(f"Follow-up task could not be verified ({type(exc).__name__}).", file=sys.stderr, flush=True)
            return self.reply(303, location="/#coordination-title")
        if self.path == "/evidence":
            if scenario in ("task", "booking"):
                result = getattr(self.case, scenario)
                reporter = self.case.write_evidence.get(scenario)
                journal = self.case.coordination.reader if reporter else None
                stage = scenario
                location = "/#coordination-title" if scenario == "task" else "/#scheduling-title"
            else:
                result = self.case.results.get(scenario)
                reporter, journal, stage = self.case.certa, self.case.journal, "hospital"
                location = "/?view=pilot#case-detail" if scenario == "unrelated" else "/#case-detail"
            if not reporter or not result or "certa" not in result:
                return self.reply(404, "Certa evidence unavailable")
            if "url" not in result["certa"]:
                try:
                    reporter.advance(result, journal, stage)
                    result["certa"].pop("error", None)
                except (httpx.HTTPError, OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as exc:
                    result["certa"]["error"] = True
                    print(f"Certa evidence check failed ({type(exc).__name__}).", file=sys.stderr, flush=True)
            return self.reply(303, location=location)
        self.case.results.pop(scenario, None)
        try:
            self.case.run(scenario)
            self.case.failed = False
        except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as exc:
            self.case.failed = True
            print(f"Portal workflow could not verify the result ({type(exc).__name__}).", file=sys.stderr, flush=True)
        return self.reply(303, location="/?view=pilot#case-detail" if scenario == "unrelated" else "/#case-detail")


def serve(port, certa_mode=False, coordination_mode=False, scheduling_mode=False):
    load_pinned_h1()
    from healthpilot2.hospital import hospital_server
    from healthpilot2.openemr_discharge import document_version
    from healthpilot3.fixture import PortalDischargeFixture

    content = FIXTURE.read_bytes()
    document = {"encounter_ref": str(uuid4()), "document_ref": str(uuid4()),
                "version_ref": document_version(content)}
    patients = {key: str(uuid4()) for key in SCENARIOS}
    identity = {
        "agent_ref": "healthcare-lab-agent", "hospital_ref": "synthetic-hospital",
        **{field: str(uuid4()) for field in ("requester_ref", "executing_tenant_ref", "executing_principal_ref")},
    }
    token = secrets.token_urlsafe(32)
    certa = None
    sources = {}
    referral = None
    if certa_mode:
        from healthpilot4.reporting import CertaEvidence

        env = os.environ
        certa = CertaEvidence(env)
        configured = json.loads(env["HC_DOCUMENT"])
        if configured["version_ref"] != document["version_ref"]:
            raise ValueError("The Certa approval must match the seeded discharge document hash")
        document.update({field: str(UUID(configured[field])) for field in ("encounter_ref", "document_ref")})
        patients["assigned"] = str(UUID(env["HC_ASSIGNED_PATIENT_REF"]))
        identity.update(
            agent_ref=env["HC_AGENT_REF"],
            requester_ref=str(UUID(env["HC_REQUESTER_REF"])),
            executing_tenant_ref=str(UUID(env["HC_EXECUTING_TENANT_REF"])),
            executing_principal_ref=str(UUID(env["HC_EXECUTING_PRINCIPAL_REF"])),
        )
        if coordination_mode or scheduling_mode:
            names = ("task", "booking") if scheduling_mode else ("task",)
            configured_sources = json.loads(env["HC_WRITE_SOURCES"])
            sources = {name: configured_sources[name] for name in names}
            referral = str(UUID(env["HC_REFERRAL_REF"]))
            actors = [identity, *(source["identity"] for source in sources.values())]
            if any(actor["requester_ref"] != identity["requester_ref"]
                   or actor["hospital_ref"] != identity["hospital_ref"]
                   or actor["executing_tenant_ref"] != identity["executing_tenant_ref"] for actor in actors):
                raise ValueError("The executors must share the synthetic requester, hospital and tenant")
            if any(len({actor[field] for actor in actors}) != len(actors)
                   for field in ("agent_ref", "executing_principal_ref")):
                raise ValueError("Use distinct agent and executor identity for every stage")
            keys = [certa.runtime_key, certa.hospital_key,
                    *(source[field] for source in sources.values() for field in ("runtime_key", "hospital_key"))]
            if len(set(keys)) != len(keys):
                raise ValueError("Use distinct source keys for every stage")
    print("Starting the disposable OpenEMR discharge fixture...", flush=True)
    with TemporaryDirectory(prefix="certa-healthpilot3-") as directory, PortalDischargeFixture() as fixture:
        fixture.seed_discharge()
        journal = Path(directory) / "decisions.sqlite"
        with ExitStack() as stack:
            endpoint = stack.enter_context(hospital_server(
                journal, openemr=fixture, assigned=patients["assigned"],
                document=document, identity=identity, token=token,
            ))
            config = {"identity": identity, "document": document, "hospital": endpoint,
                      "hospital_token": token, "follow_up": tomllib.loads(content.decode())["follow_up"],
                      "runtime_key": None, "endpoint": None}
            case = DischargeCase(journal, config, patients, certa=certa)
            if coordination_mode or scheduling_mode:
                from healthpilot3.coordination import coordination_server

                case.coordination = stack.enter_context(coordination_server(
                    Path(directory), fixture, identity, patients["assigned"], document, referral,
                    sources.get("task", {}).get("identity"),
                ))
            if scheduling_mode:
                from healthpilot3.scheduling import scheduling_server

                case.scheduling = stack.enter_context(scheduling_server(
                    case.coordination, identity, sources.get("booking", {}).get("identity"),
                ))
            if sources:
                case.write_evidence = {name: CertaEvidence(os.environ, source) for name, source in sources.items()}
            handler = partial(PortalHandler, case=case, csrf=secrets.token_urlsafe(32))
            with HTTPServer(("127.0.0.1", port), handler) as server:
                print(f"Hospital Operations Portal: http://127.0.0.1:{server.server_port}", flush=True)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--certa", action="store_true", help="Use a disposable loopback Certa stack")
    parser.add_argument("--coordination", action="store_true", help="Enable the disposable follow-up task operation")
    parser.add_argument("--scheduling", action="store_true", help="Enable the local task and booking operations")
    args = parser.parse_args()
    serve(args.port, args.certa, args.coordination, args.scheduling)
