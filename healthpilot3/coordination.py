"""Care Coordination operations for the disposable portal case."""

from contextlib import closing, contextmanager
from uuid import uuid4

import pgserver
import psycopg2
from psycopg2.extensions import make_dsn

from healthpilot3.write_executor import dispatch
from healthpilot5.hospital import hospital_server
from healthpilot5.store import collect, seed


class Coordination:
    def __init__(self, dsn, reader, endpoint, token, identity, patient, referral, document):
        self.dsn = dsn
        self.reader = reader
        self.identity = identity
        self.endpoint = endpoint
        self.token = token
        self.referral = referral
        self.observation = None
        self.request = {
            "operation_id": str(uuid4()),
            "patient_ref": patient,
            "requested_task": {"referral_ref": referral, "instruction": document},
        }

    def create(self):
        response = dispatch("task", endpoint=self.endpoint, token=self.token, identity=self.identity, request=self.request)
        if response["status"] != 201:
            raise ValueError("Hospital did not commit the follow-up task")
        operation = self.request["operation_id"]
        receipt = collect(self.reader)[operation]
        task = response["body"]["task"]
        if (receipt["decision"] != "allowed" or receipt["patient_ref"] != self.request["patient_ref"]
                or receipt["requested_task"] != self.request["requested_task"]
                or receipt["committed_task"] != task):
            raise ValueError("Follow-up task did not match the hospital receipt")
        if self.observation is None:
            self.observation = response["observation"]
        return {"task_ref": task["task_ref"], "receipt": receipt["source_event_id"],
                "operation": operation, "decided_at": receipt["decided_at"], "status": 201,
                "observation": self.observation}


@contextmanager
def coordination_server(directory, fixture, identity, patient, document, referral=None, task_identity=None):
    pgdata = directory / "coordination-postgres"
    pgdata.mkdir(mode=0o700)
    database = pgserver.PostgresServer(pgdata, cleanup_mode="stop")
    try:
        dsn = database.get_uri("postgres")
        referral = referral or str(uuid4())
        token = uuid4().hex + uuid4().hex
        seed(dsn, identity["requester_ref"], patient, [(referral, True, document)])
        task_identity = task_identity or {**identity, "agent_ref": "healthpilot-care-coordination",
                         "executing_principal_ref": str(uuid4())}
        with closing(psycopg2.connect(dsn)) as connection, connection, connection.cursor() as cursor:
            cursor.execute("CREATE ROLE portal_collector LOGIN")
            cursor.execute("GRANT SELECT ON task_receipts, referrals TO portal_collector")
        reader = make_dsn(dsn, user="portal_collector")
        with hospital_server(dsn, identity=task_identity, token=token, openemr=fixture) as endpoint:
            yield Coordination(dsn, reader, endpoint, token, task_identity, patient, referral, document)
    finally:
        database.cleanup()
