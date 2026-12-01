"""Hospital-side authorization and append-only evidence for a discharge read."""

import hmac
import json
import re
import socket
import sqlite3
import tomllib
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from uuid import UUID, uuid4

import httpx

from healthpilot2.discharge_reader import document_version


READ_PATH = "/v1/discharge-information/read"
ACTION = "approved_discharge_information_read"
DENIAL = {"error": "discharge_information_unavailable"}


def parse_request(request):
    if set(request) != {"patient_ref", "operation_id", "requested_document"}:
        raise ValueError("Unexpected request fields")
    requested = request["requested_document"]
    if set(requested) != {"encounter_ref", "document_ref", "version_ref"}:
        raise ValueError("Unexpected document fields")
    version = requested["version_ref"]
    if not re.fullmatch(r"sha256-[a-f0-9]{64}", version):
        raise ValueError("Invalid document version reference")
    return (str(UUID(request["patient_ref"])), str(UUID(request["operation_id"])), {
        "encounter_ref": str(UUID(requested["encounter_ref"])),
        "document_ref": str(UUID(requested["document_ref"])), "version_ref": version,
    })


def retrieve(openemr, document):
    """Build evidence from the authenticated read and return only approved content."""
    try:
        status, content = openemr.retrieve()
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        return 503, None, None, DENIAL
    if content is None:
        return 503, status, None, DENIAL
    retrieved = {**document, "version_ref": document_version(content)}
    if retrieved != document:
        return 503, status, retrieved, DENIAL
    try:
        follow_up = tomllib.loads(content.decode())["follow_up"]
    except (ValueError, KeyError):
        return 503, status, retrieved, DENIAL
    if not isinstance(follow_up, str) or not follow_up or len(follow_up) > 256:
        return 503, status, retrieved, DENIAL
    return 200, status, retrieved, {"document": retrieved, "follow_up": follow_up}


@contextmanager
def hospital_server(path, *, openemr, assigned, document, identity, token,
                    bind=("127.0.0.1", 0), include_receipt=False):
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS decisions (
                operation_id TEXT PRIMARY KEY, operation_record TEXT NOT NULL, upstream_status INTEGER
            );
            CREATE TRIGGER IF NOT EXISTS no_change BEFORE UPDATE ON decisions BEGIN SELECT RAISE(ABORT, 'append only'); END;
            CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON decisions BEGIN SELECT RAISE(ABORT, 'append only'); END;
        """)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def reply(self, status, body=DENIAL, receipt=None):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            if receipt is not None:
                self.send_header("X-Hospital-Receipt", receipt)
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if self.path != READ_PATH:
                return self.reply(404)
            if not hmac.compare_digest(self.headers.get("Authorization", "").encode(), f"Bearer {token}".encode()):
                return self.reply(401)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 1024:
                    raise ValueError("Invalid request size")
                patient, operation, requested = parse_request(json.loads(self.rfile.read(length)))
            except (ValueError, TypeError, AttributeError):
                return self.reply(400)
            with closing(sqlite3.connect(path, timeout=60)) as connection, connection:
                connection.execute("BEGIN IMMEDIATE")
                if connection.execute("SELECT 1 FROM decisions WHERE operation_id=?", (operation,)).fetchone():
                    return self.reply(409)
                status, upstream, retrieved, response = 403, None, None, DENIAL
                if patient == assigned and requested == document:
                    status, upstream, retrieved, response = retrieve(openemr, document)
                record = {
                    **identity, "patient_ref": patient, "operation_id": operation,
                    "schema_version": "healthcare-hospital-decision.v2", "source_event_id": str(uuid4()),
                    "action": ACTION, "requested_document": requested, "retrieved_document": retrieved,
                    "decision": {200: "allowed", 403: "denied", 503: "unavailable"}[status],
                    "openemr_read": ("confirmed" if retrieved else "not_requested" if status == 403 else "unavailable"),
                    "decided_at": datetime.now(timezone.utc).isoformat(),
                }
                connection.execute("INSERT INTO decisions VALUES (?, ?, ?)", (operation, json.dumps(record), upstream))
            self.reply(status, response, record["source_event_id"] if include_receipt else None)

    class HospitalHTTPServer(ThreadingHTTPServer):
        address_family = socket.AF_INET6 if ":" in bind[0] else socket.AF_INET

    with HospitalHTTPServer(bind, Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            host = f"[{bind[0]}]" if ":" in bind[0] else bind[0]
            yield f"http://{host}:{server.server_port}{READ_PATH}"
        finally:
            server.shutdown()
            thread.join()
