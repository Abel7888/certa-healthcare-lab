"""Loopback Care Coordination Hospital API for synthetic rehearsal."""

import hmac
import json
import re
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from uuid import UUID

import httpx
import psycopg2

from healthpilot5.store import DENIAL, decide

PATH = "/v1/care-coordination/tasks"
INPUT_LIMIT = 4096


def _request(body):
    if not isinstance(body, dict) or set(body) != {"operation_id", "patient_ref", "requested_task"}:
        raise ValueError("Invalid task request")
    basis = body["requested_task"]
    if not isinstance(basis, dict) or set(basis) != {"referral_ref", "instruction"}:
        raise ValueError("Invalid referral binding")
    instruction = basis["instruction"]
    if not isinstance(instruction, dict) or set(instruction) != {"encounter_ref", "document_ref", "version_ref"}:
        raise ValueError("Invalid instruction binding")
    version = instruction["version_ref"]
    if not isinstance(version, str) or not re.fullmatch(r"sha256-[0-9a-f]{64}", version):
        raise ValueError("Invalid content hash")
    refs = [body["operation_id"], body["patient_ref"], basis["referral_ref"],
            instruction["encounter_ref"], instruction["document_ref"]]
    if not all(isinstance(ref, str) for ref in refs):
        raise ValueError("Invalid opaque reference")
    operation, patient, referral, encounter, document = (str(UUID(ref)) for ref in refs)
    return {"operation_id": operation, "patient_ref": patient, "requested_task": {
        "referral_ref": referral,
        "instruction": {"encounter_ref": encounter, "document_ref": document, "version_ref": version},
    }}


@contextmanager
def hospital_server(dsn, *, identity, token, openemr):
    def retrieve():
        try:
            return openemr.retrieve()
        except (httpx.HTTPError, ValueError):
            return None, None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            return

        def reply(self, status, body):
            encoded = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_POST(self):
            if self.path != PATH:
                return self.reply(404, DENIAL)
            if not hmac.compare_digest(self.headers.get("Authorization", "").encode(), f"Bearer {token}".encode()):
                return self.reply(401, DENIAL)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= INPUT_LIMIT:
                    raise ValueError("Invalid request length")
                request = _request(json.loads(self.rfile.read(size)))
            except (ValueError, RecursionError):
                return self.reply(400, DENIAL)
            try:
                status, body = decide(dsn, identity, request, retrieve)
            except psycopg2.Error:
                return self.reply(503, DENIAL)
            return self.reply(status, body)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}{PATH}"
        finally:
            server.shutdown()
            thread.join()
