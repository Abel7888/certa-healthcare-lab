"""Authoritative synthetic Scheduling state in the hospital PostgreSQL database."""

import hashlib
import json
from contextlib import closing
from datetime import datetime, timezone
from uuid import uuid4

import psycopg2
from psycopg2.extras import Json, RealDictCursor

ACTION = "follow_up_appointment_book"
DENIAL = {"error": "follow_up_booking_unavailable"}
CONFLICT = {"error": "booking_operation_conflict"}

SCHEMA = """
CREATE TABLE booking_slots (slot_ref uuid PRIMARY KEY, eligible boolean NOT NULL);
CREATE TABLE booking_operations (
    booking_operation_id uuid PRIMARY KEY,
    request_sha256 text NOT NULL,
    first_attempt_id uuid NOT NULL UNIQUE
);
CREATE TABLE booking_receipts (
    operation_id uuid PRIMARY KEY,
    attempt_sha256 text NOT NULL,
    http_status integer NOT NULL CHECK (http_status IN (200, 201, 403, 404, 409)),
    evidence jsonb NOT NULL
);
ALTER TABLE booking_operations ADD FOREIGN KEY (first_attempt_id)
    REFERENCES booking_receipts DEFERRABLE INITIALLY DEFERRED;
CREATE TABLE bookings (
    appointment_id uuid PRIMARY KEY,
    booking_operation_id uuid UNIQUE NOT NULL REFERENCES booking_operations,
    referral_ref uuid UNIQUE NOT NULL REFERENCES referrals,
    patient_ref uuid NOT NULL,
    task_ref uuid NOT NULL REFERENCES tasks,
    instruction jsonb NOT NULL
);
CREATE TABLE slot_reservations (
    slot_ref uuid PRIMARY KEY REFERENCES booking_slots,
    appointment_id uuid UNIQUE NOT NULL REFERENCES bookings
);
CREATE TABLE booking_audit_outbox (
    event_id uuid PRIMARY KEY,
    operation_id uuid UNIQUE NOT NULL REFERENCES booking_receipts
);
"""


def seed_slots(dsn, slots):
    with closing(psycopg2.connect(dsn)) as connection, connection, connection.cursor() as cursor:
        cursor.execute(SCHEMA)
        for table in ("booking_operations", "bookings", "slot_reservations", "booking_receipts", "booking_audit_outbox"):
            cursor.execute(f"""CREATE TRIGGER preserve_history BEFORE UPDATE OR DELETE OR TRUNCATE ON {table}
                FOR EACH STATEMENT EXECUTE FUNCTION preserve_task_history()""")
        cursor.executemany("INSERT INTO booking_slots VALUES (%s, %s)", slots)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _result(status, evidence):
    if status in (200, 201):
        return status, {"booking": evidence["confirmed_booking"]}
    return status, CONFLICT if status == 409 else DENIAL


def _receipt(cursor, attempt_digest, identity, request, status, reason, booking=None,
             first_attempt=None):
    event = str(uuid4())
    operation = request["operation_id"]
    evidence = {
        **identity, **request, "action": ACTION, "schema_version": "healthcare-hospital-decision.v4",
        "source_event_id": event, "decided_at": datetime.now(timezone.utc).isoformat(),
        "decision": "allowed" if booking else "unavailable" if status == 404 else "denied",
        "decision_reason": reason,
        "confirmed_booking": booking, "original_attempt_id": first_attempt, "booking_count": None,
    }
    cursor.execute("INSERT INTO booking_receipts VALUES (%s, %s, %s, %s)",
                   (operation, attempt_digest, status, Json(evidence)))
    cursor.execute("INSERT INTO booking_audit_outbox VALUES (%s, %s)", (event, operation))
    return _result(status, evidence)


def decide(dsn, identity, request):
    """Serialize attempts and the logical booking so a reply follows the transaction commit."""
    attempt = request["operation_id"]
    operation = request["booking_operation_id"]
    patient = request["patient_ref"]
    basis = request["requested_booking"]
    digest = _digest([identity, patient, basis])
    attempt_digest = _digest([digest, operation, request["attempt_kind"]])
    with closing(psycopg2.connect(dsn)) as connection, connection, connection.cursor(
        cursor_factory=RealDictCursor
    ) as cursor:
        for key in (f"booking-attempt:{attempt}", f"booking-operation:{operation}"):
            cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))
        cursor.execute("""SELECT active FROM assignments
                          WHERE requester_ref=%s AND patient_ref=%s FOR SHARE""",
                       (identity["requester_ref"], patient))
        assignment = cursor.fetchone()
        assigned = assignment is not None and assignment["active"]
        cursor.execute("SELECT * FROM booking_receipts WHERE operation_id=%s", (attempt,))
        previous = cursor.fetchone()
        if previous:
            if previous["attempt_sha256"] != attempt_digest:
                return 409, CONFLICT
            if previous["http_status"] in (200, 201) and not assigned:
                return 403, DENIAL
            return _result(previous["http_status"], previous["evidence"])

        cursor.execute("""SELECT op.request_sha256, op.first_attempt_id::text, receipt.http_status, receipt.evidence
                          FROM booking_operations op JOIN booking_receipts receipt
                            ON receipt.operation_id=op.first_attempt_id
                          WHERE op.booking_operation_id=%s""", (operation,))
        original = cursor.fetchone()
        if original and original["request_sha256"] != digest:
            status, reason, booking, first = 409, "operation_conflict", None, None
        elif not assigned:
            status, reason, booking, first = 403, "patient_not_assigned", None, None
        elif original:
            first = original["first_attempt_id"]
            booking = original["evidence"]["confirmed_booking"]
            if booking:
                status = 200
                reason = "booking_reconciled" if request["attempt_kind"] == "reconcile" else "booking_replayed"
            else:
                status, reason = original["http_status"], original["evidence"]["decision_reason"]
        elif request["attempt_kind"] == "reconcile":
            status, reason, booking, first = 404, "operation_not_found", None, None
        else:
            cursor.execute("INSERT INTO booking_operations VALUES (%s, %s, %s)", (operation, digest, attempt))
            status, reason, booking = _book(cursor, operation, patient, basis)
            first = attempt
        # Bind even an unauthorized original create to its normalized input.
        if not original and not assigned and request["attempt_kind"] == "create":
            cursor.execute("INSERT INTO booking_operations VALUES (%s, %s, %s)", (operation, digest, attempt))
            first = attempt
        return _receipt(cursor, attempt_digest, identity, request, status, reason, booking, first)


def _book(cursor, operation, patient, basis):
    referral = basis["referral_ref"]
    cursor.execute("SELECT patient_ref::text, active, instruction FROM referrals WHERE referral_ref=%s FOR UPDATE",
                   (referral,))
    row = cursor.fetchone()
    if row is None:
        return 403, "referral_missing", None
    if row["patient_ref"] != patient:
        return 403, "referral_patient_mismatch", None
    if not row["active"]:
        return 403, "referral_inactive", None
    if row["instruction"] != basis["instruction"]:
        return 403, "instruction_not_approved", None

    cursor.execute("""SELECT t.patient_ref::text, t.referral_ref::text, t.instruction,
                             t.operation_id::text, r.evidence->>'source_event_id' AS receipt_ref
                      FROM tasks t JOIN task_receipts r USING (operation_id)
                      WHERE t.task_ref=%s AND r.http_status=201""", (basis["task_ref"],))
    task = cursor.fetchone()
    if task is None:
        return 403, "coordination_task_missing", None
    if (task["patient_ref"], task["referral_ref"], task["instruction"]) != (patient, referral, basis["instruction"]):
        return 403, "coordination_task_mismatch", None
    cursor.execute("SELECT 1 FROM bookings WHERE referral_ref=%s", (referral,))
    if cursor.fetchone():
        return 403, "referral_already_booked", None

    slot = basis["slot_ref"]
    cursor.execute("SELECT eligible FROM booking_slots WHERE slot_ref=%s FOR UPDATE", (slot,))
    row = cursor.fetchone()
    if row is None or not row["eligible"]:
        return 403, "slot_ineligible", None
    cursor.execute("SELECT 1 FROM slot_reservations WHERE slot_ref=%s", (slot,))
    if cursor.fetchone():
        return 403, "slot_already_reserved", None
    appointment = str(uuid4())
    cursor.execute("INSERT INTO bookings VALUES (%s, %s, %s, %s, %s, %s)",
                   (appointment, operation, referral, patient, basis["task_ref"], Json(basis["instruction"])))
    cursor.execute("INSERT INTO slot_reservations VALUES (%s, %s)", (slot, appointment))
    return 201, "booking_committed", {
        **basis, "appointment_id": appointment,
        "coordination_operation_id": task["operation_id"], "coordination_receipt_ref": task["receipt_ref"],
    }


def collect(dsn):
    """Read outbox receipts and count active bookings by patient and referral in a separate snapshot."""
    with closing(psycopg2.connect(dsn)) as connection, connection, connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        cursor.execute("""SELECT r.evidence FROM booking_audit_outbox o JOIN booking_receipts r USING (operation_id)
                          WHERE o.event_id::text = r.evidence->>'source_event_id'
                          ORDER BY r.evidence->>'decided_at', o.operation_id""")
        evidence = [record for (record,) in cursor.fetchall()]
        for record in evidence:
            if record["confirmed_booking"] is None:
                continue
            referral = record["requested_booking"]["referral_ref"]
            cursor.execute("""SELECT count(*) FROM bookings b JOIN referrals r USING (referral_ref)
                              WHERE r.referral_ref=%s AND r.patient_ref=%s""",
                           (referral, record["patient_ref"]))
            record["booking_count"] = {"referral_ref": referral, "active_bookings": cursor.fetchone()[0]}
        return {row["operation_id"]: row for row in evidence}
