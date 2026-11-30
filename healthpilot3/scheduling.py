"""Scheduling operations for the disposable portal case."""

from contextlib import closing, contextmanager
from uuid import uuid4

import psycopg2

from healthpilot3.write_executor import dispatch

from healthpilot6.hospital import hospital_server
from healthpilot6.store import collect, seed_slots


class Scheduling:
    def __init__(self, coordination, endpoint, token, identity, slot):
        self.coordination = coordination
        self.endpoint = endpoint
        self.token = token
        self.slot = slot
        self.identity = identity
        self.operation = str(uuid4())
        self.attempt = None

    def book(self, task):
        if self.attempt is None:
            self.attempt = str(uuid4())
        coordination = self.coordination.request
        basis = {**coordination["requested_task"], "task_ref": task["task_ref"], "slot_ref": self.slot}
        request = {
            "operation_id": self.attempt,
            "booking_operation_id": self.operation,
            "patient_ref": coordination["patient_ref"],
            "requested_booking": basis,
        }
        response = dispatch("booking", endpoint=self.endpoint, token=self.token, identity=self.identity, request=request)
        if response["status"] not in (200, 201):
            raise ValueError("Hospital did not confirm the appointment")
        receipt = collect(self.coordination.reader)[self.attempt]
        appointment = response["body"]["booking"]
        expected = {**basis, "appointment_id": appointment["appointment_id"],
                    "coordination_operation_id": task["operation"], "coordination_receipt_ref": task["receipt"]}
        if (receipt["decision"] != "allowed" or receipt["booking_operation_id"] != self.operation
                or receipt["patient_ref"] != request["patient_ref"] or receipt["requested_booking"] != basis
                or receipt["confirmed_booking"] != appointment or appointment != expected
                or receipt["booking_count"] != {"referral_ref": basis["referral_ref"], "active_bookings": 1}):
            raise ValueError("Appointment did not match the verified booking receipt")
        result = {"appointment_id": appointment["appointment_id"], "receipt": receipt["source_event_id"],
                  "operation": self.attempt, "decided_at": receipt["decided_at"], "status": response["status"],
                  "observation": response["observation"]}
        self.attempt = None
        return result


@contextmanager
def scheduling_server(coordination, identity, scheduler=None):
    slot, token = str(uuid4()), uuid4().hex + uuid4().hex
    seed_slots(coordination.dsn, [(slot, True)])
    scheduler = scheduler or {**identity, "agent_ref": "healthpilot-scheduling", "executing_principal_ref": str(uuid4())}
    with closing(psycopg2.connect(coordination.dsn)) as connection, connection, connection.cursor() as cursor:
        cursor.execute("GRANT SELECT ON bookings, booking_receipts, booking_audit_outbox TO portal_collector")
    with hospital_server(coordination.dsn, identity=scheduler, token=token) as endpoint:
        yield Scheduling(coordination, endpoint, token, scheduler, slot)
