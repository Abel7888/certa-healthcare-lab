"""Authenticated loopback Hospital Scheduling endpoint for synthetic records."""

import hmac
import json
import socket
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from time import sleep
from uuid import UUID

import psycopg2

from healthpilot5.hospital import INPUT_LIMIT, _request as task_request
from healthpilot6.store import DENIAL, decide

PATH = "/v1/follow-up-bookings"
ROUTES = {PATH: "create", f"{PATH}/reconcile": "reconcile"}


def _request(body, attempt_kind):
    if not isinstance(body, dict) or set(body) != {
        "operation_id", "patient_ref", "booking_operation_id", "requested_booking",
    }:
        raise ValueError("Invalid booking request")
    basis = body["requested_booking"]
    if not isinstance(basis, dict) or set(basis) != {"referral_ref", "task_ref", "instruction", "slot_ref"}:
        raise ValueError("Invalid booking basis")
    normalized = task_request({
        "operation_id": body["operation_id"], "patient_ref": body["patient_ref"],
        "requested_task": {"referral_ref": basis["referral_ref"], "instruction": basis["instruction"]},
    })
    values = (body["booking_operation_id"], basis["task_ref"], basis["slot_ref"])
    if not all(isinstance(ref, str) for ref in values):
        raise ValueError("Invalid opaque reference")
    booking_operation, task, slot = (str(UUID(ref)) for ref in values)
    task_basis = normalized.pop("requested_task")
    return {**normalized, "booking_operation_id": booking_operation, "attempt_kind": attempt_kind,
            "requested_booking": {**task_basis, "task_ref": task, "slot_ref": slot}}


@contextmanager
def hospital_server(dsn, *, identity, token, lose_response_for=None):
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
            kind = ROUTES.get(self.path)
            if kind is None:
                return self.reply(404, DENIAL)
            if not hmac.compare_digest(self.headers.get("Authorization", "").encode(), f"Bearer {token}".encode()):
                return self.reply(401, DENIAL)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= INPUT_LIMIT:
                    raise ValueError("Invalid request length")
                request = _request(json.loads(self.rfile.read(size)), kind)
            except (ValueError, RecursionError):
                return self.reply(400, DENIAL)
            try:
                status, body = decide(dsn, identity, request)
            except psycopg2.Error:
                return self.reply(503, DENIAL)
            if status == 201 and request["operation_id"] == lose_response_for:
                # Exercise a timeout before headers after the transaction has committed.
                sleep(0.75)
                   self.request.shutdown(socket.SHUT_WR)
                return
            return self.reply(status, body)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}{PATH}"
        finally:
            server.shutdown()
            thread.join()
