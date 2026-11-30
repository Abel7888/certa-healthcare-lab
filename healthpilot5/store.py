"""The hospital lab PostgreSQL store owns referrals, tasks and decision receipts."""

import hashlib
import json
from contextlib import closing
from datetime import datetime, timezone
from uuid import uuid4

import psycopg2
from psycopg2.extras import Json, RealDictCursor

ACTION = "care_coordination_task_create"
DENIAL = {"error": "care_coordination_task_unavailable"}
CONFLICT = {"error": "operation_conflict"}

SCHEMA = """
CREATE TABLE assignments (
    requester_ref uuid NOT NULL,
    patient_ref uuid NOT NULL,
    active boolean NOT NULL,
    PRIMARY KEY (requester_ref, patient_ref)
);
CREATE TABLE referrals (
    referral_ref uuid PRIMARY KEY,
    patient_ref uuid NOT NULL,
    active boolean NOT NULL,
    instruction jsonb NOT NULL
);
CREATE TABLE task_operations (
    operation_id uuid PRIMARY KEY,
    request_sha256 text NOT NULL
);
CREATE TABLE task_receipts (
    operation_id uuid PRIMARY KEY REFERENCES task_operations,
    http_status integer NOT NULL CHECK (http_status IN (201, 403)),
    evidence jsonb NOT NULL
);
CREATE TABLE tasks (
    task_ref uuid PRIMARY KEY,
    operation_id uuid NOT NULL UNIQUE REFERENCES task_receipts DEFERRABLE INITIALLY DEFERRED,
    referral_ref uuid NOT NULL UNIQUE REFERENCES referrals,
    patient_ref uuid NOT NULL,
    instruction jsonb NOT NULL
);
CREATE FUNCTION preserve_task_history() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Care Coordination task history is append-only';
END $$;
CREATE TRIGGER preserve_tasks BEFORE UPDATE OR DELETE OR TRUNCATE ON tasks
FOR EACH STATEMENT EXECUTE FUNCTION preserve_task_history();
CREATE TRIGGER preserve_task_operations BEFORE UPDATE OR DELETE OR TRUNCATE ON task_operations
FOR EACH STATEMENT EXECUTE FUNCTION preserve_task_history();
CREATE TRIGGER preserve_task_receipts BEFORE UPDATE OR DELETE OR TRUNCATE ON task_receipts
FOR EACH STATEMENT EXECUTE FUNCTION preserve_task_history();
"""


def seed(dsn, requester, patient, referrals):
    with closing(psycopg2.connect(dsn)) as connection, connection, connection.cursor() as cursor:
        cursor.execute(SCHEMA)
        cursor.execute("INSERT INTO assignments VALUES (%s, %s, true)", (requester, patient))
        cursor.executemany("INSERT INTO referrals VALUES (%s, %s, %s, %s)",
                           [(ref, patient, active, Json(instruction)) for ref, active, instruction in referrals])


def decide(dsn, identity, request, retrieve):
    """Return only once the effect and its receipt have committed together."""
    operation = request["operation_id"]
    patient = request["patient_ref"]
    basis = request["requested_task"]
    digest = hashlib.sha256(json.dumps({**identity, **request}, sort_keys=True,
                                      separators=(",", ":")).encode()).hexdigest()
    with closing(psycopg2.connect(dsn)) as connection, connection, connection.cursor(
        cursor_factory=RealDictCursor
    ) as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (operation,))
        cursor.execute("""SELECT op.request_sha256, receipt.http_status, receipt.evidence
                          FROM task_operations op LEFT JOIN task_receipts receipt USING (operation_id)
                          WHERE op.operation_id=%s""", (operation,))
        previous = cursor.fetchone()
        if previous and previous["request_sha256"] != digest:
            return 409, CONFLICT
        if previous is None:
            cursor.execute("INSERT INTO task_operations VALUES (%s, %s)", (operation, digest))

        cursor.execute("""SELECT active FROM assignments
                          WHERE requester_ref=%s AND patient_ref=%s FOR SHARE""",
                       (identity["requester_ref"], patient))
        assignment = cursor.fetchone()
        assigned = assignment is not None and assignment["active"]
        if previous and previous["http_status"] is not None:
            task = previous["evidence"]["committed_task"]
            if task and not assigned:
                return 403, DENIAL
            return previous["http_status"], {"task": task} if task else DENIAL

        status, reason, referral_state, task = _attempt(cursor, patient, operation, assigned, basis, retrieve)
        if status == 503:
            # Keep the operation bound to its first input. An identical retry can check OpenEMR again.
            return status, DENIAL
        evidence = {
            **identity, **request, "action": ACTION, "schema_version": "healthcare-hospital-decision.v3",
            "source_event_id": str(uuid4()), "decided_at": datetime.now(timezone.utc).isoformat(),
            "decision": {201: "allowed", 403: "denied"}[status],
            "decision_reason": reason, "referral_state": referral_state, "committed_task": task,
        }
        cursor.execute("INSERT INTO task_receipts VALUES (%s, %s, %s)", (operation, status, Json(evidence)))
        return status, {"task": task} if task else DENIAL


def _attempt(cursor, patient, operation, assigned, basis, retrieve):
    if not assigned:
        return 403, "patient_not_assigned", "not_checked", None
    referral = basis["referral_ref"]
    cursor.execute("SELECT patient_ref::text, active, instruction FROM referrals WHERE referral_ref=%s FOR UPDATE",
                   (referral,))
    row = cursor.fetchone()
    if row is None:
        return 403, "referral_missing", "missing", None
    if row["patient_ref"] != patient:
        return 403, "referral_patient_mismatch", "not_checked", None
    if not row["active"]:
        return 403, "referral_inactive", "inactive", None
    if basis["instruction"] != row["instruction"]:
        return 403, "instruction_not_approved", "active", None
    cursor.execute("SELECT 1 FROM tasks WHERE referral_ref=%s", (referral,))
    if cursor.fetchone():
        return 403, "referral_task_exists", "active", None
    upstream_status, content = retrieve()
    if upstream_status != 200 or content is None:
        return 503, "instruction_unavailable", "active", None
    from healthpilot2.openemr_discharge import document_version

    instruction = {**row["instruction"], "version_ref": document_version(content)}
    if instruction != row["instruction"]:
        return 403, "instruction_content_mismatch", "active", None
    cursor.execute("""INSERT INTO tasks VALUES (%s, %s, %s, %s, %s)
                      RETURNING task_ref::text, referral_ref::text, instruction""",
                   (str(uuid4()), operation, referral, patient, Json(instruction)))
    return 201, "task_committed", "active", dict(cursor.fetchone())


def collect(dsn):
    """Read committed hospital receipts from a separate read-only connection."""
    with closing(psycopg2.connect(dsn)) as connection, connection, connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION READ ONLY")
        cursor.execute("SELECT evidence FROM task_receipts ORDER BY evidence->>'decided_at', operation_id")
        return {row["operation_id"]: row for (row,) in cursor.fetchall()}
