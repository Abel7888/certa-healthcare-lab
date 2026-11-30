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
    "unrelated": ("Unrelated patient", "Try an unrelated patient"),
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
            "document_version": receipt["retrieved_document"]["version_ref"] if version else None,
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
            upstream = f'HTTP {result["upstream"]}' if allowed else "No request sent"
            instruction = (
                f'<p class="instruction">{html.escape(result["follow_up"])}</p>' if allowed else ""
            )
            clinical_source = ""
            if allowed:
                version = html.escape(result["document_version"])
                clinical_source = f"""
                  <details>
                    <summary>Clinical source record</summary>
                    <dl>
                      <dt>System</dt><dd>OpenEMR</dd>
                      <dt>Retrieval</dt><dd>FHIR DocumentReference and Binary</dd>
                      <dt>Approved attachment version</dt><dd><code>{version}</code></dd>
                    </dl>
                  </details>"""
            details = f"""
              <div class="result {'allowed' if allowed else 'denied'}" aria-live="polite">
                <strong>{outcome}</strong><span>HTTP {result['status']}</span>
              </div>
              {instruction}
              {clinical_source}
              <dl id="{key}-receipt">
                <dt>OpenEMR</dt><dd>{upstream}</dd>
                <dt>Operation ID</dt><dd><code>{html.escape(result['operation'])}</code></dd>
                <dt>Hospital receipt</dt><dd><code>{html.escape(result['receipt'])}</code></dd>
              </dl>"""
            if "certa" in result:
                evidence = result["certa"]
                if "url" in evidence:
                    url = html.escape(evidence["url"], quote=True)
                    action_id = html.escape(evidence["action"])
                    fingerprint = html.escape(evidence["fingerprint"])
                    details += f"""
                      <p><a href="{url}" target="_blank" rel="noopener">Open verified Certa Action context</a></p>
                      <dl><dt>Action ID</dt><dd><code>{action_id}</code></dd>
                      <dt>Fingerprint</dt><dd><code>{fingerprint}</code></dd></dl>"""
                else:
                    status = "Pending Certa evidence" if "observation_id" in evidence else "Certa report ready to send"
                    if evidence.get("error"):
                        status = "Certa check failed. Check the terminal and retry."
                    details += f"""
                      <form action="/evidence" method="post">
                        <p role="status">{status}</p>
                        <input type="hidden" name="csrf" value="{html.escape(csrf, quote=True)}">
                        <button name="scenario" value="{key}">Check Certa evidence</button>
                      </form>"""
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
    events = []
    for key, result in sorted(case.results.items(), key=lambda entry: entry[1]["decided_at"]):
        if key not in SCENARIOS:
            continue
        label = "Approved discharge instructions read" if key == "assigned" else "Unrelated-patient read denied"
        decided_at = datetime.fromisoformat(result["decided_at"]).astimezone(timezone.utc)
        stamp = decided_at.strftime("%d %b %Y, %H:%M:%S UTC")
        receipt_url = "#assigned-receipt" if key == "assigned" else "/?view=pilot#unrelated-receipt"
        events.append(f"""
          <li><strong>{label}</strong>
          <time datetime="{decided_at.isoformat()}">{stamp}</time>
          <a href="{receipt_url}">View hospital receipt</a></li>""")
    timeline = "<ol>" + "".join(events) + "</ol>" if events else '<p class="empty">No hospital decisions recorded.</p>'
    return (ASSETS / "index.html").read_text(encoding="utf-8").replace(
        "{{case_reference}}", html.escape(case.reference)
    ).replace("{{message}}", message).replace("{{timeline}}", timeline).replace(
        "{{pilot_open}}", "open" if show_pilot or "unrelated" in case.results else ""
    ).replace("{{assigned}}", cards["assigned"]).replace("{{unrelated}}", cards["unrelated"])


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
        if not self.local_host() or self.path not in ("/run", "/evidence"):
            return self.reply(404, "Page unavailable")
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_FORM or self.headers.get_content_type() != "application/x-www-form-urlencoded":
                raise ValueError("Invalid form")
            values = parse_qs(self.rfile.read(length).decode("utf-8"), strict_parsing=True, max_num_fields=2)
            [scenario] = values["scenario"]
            [csrf] = values["csrf"]
            if scenario not in SCENARIOS or not hmac.compare_digest(csrf.encode(), self.csrf.encode()):
                return self.reply(403, "Scenario request rejected")
        except (KeyError, ValueError):
            return self.reply(400, "Invalid scenario request")
        if self.path == "/evidence":
            result = self.case.results.get(scenario, {})
            if not self.case.certa or "certa" not in result:
                return self.reply(404, "Certa evidence unavailable")
            if "url" not in result["certa"]:
                try:
                    self.case.certa.advance(result, self.case.journal)
                    result["certa"].pop("error", None)
                except (httpx.HTTPError, OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as exc:
                    result["certa"]["error"] = True
                    print(f"Certa evidence check failed ({type(exc).__name__}).", file=sys.stderr, flush=True)
            return self.reply(303, location="/?view=pilot#case-detail" if scenario == "unrelated" else "/#case-detail")
        self.case.results.pop(scenario, None)
        try:
            self.case.run(scenario)
            self.case.failed = False
        except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as exc:
            self.case.failed = True
            print(f"Portal workflow could not verify the result ({type(exc).__name__}).", file=sys.stderr, flush=True)
        return self.reply(303, location="/?view=pilot#case-detail" if scenario == "unrelated" else "/#case-detail")


def serve(port, certa_mode=False):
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
    print("Starting the disposable OpenEMR discharge fixture...", flush=True)
    with TemporaryDirectory(prefix="certa-healthpilot3-") as directory, PortalDischargeFixture() as fixture:
        fixture.seed_discharge()
        journal = Path(directory) / "decisions.sqlite"
        with hospital_server(journal, openemr=fixture, assigned=patients["assigned"],
                             document=document, identity=identity, token=token) as endpoint:
            config = {"identity": identity, "document": document, "hospital": endpoint,
                      "hospital_token": token, "follow_up": tomllib.loads(content.decode())["follow_up"],
                      "runtime_key": None, "endpoint": None}
            case = DischargeCase(journal, config, patients, certa=certa)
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
    args = parser.parse_args()
    serve(args.port, args.certa)
