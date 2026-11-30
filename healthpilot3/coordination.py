"""Care Coordination operations for the disposable portal case."""

from contextlib import contextmanager
from uuid import uuid4

import httpx
import pgserver

from healthpilot5.hospital import hospital_server
from healthpilot5.store import collect, seed


class Coordination:
    def __init__(self, dsn, endpoint, token, patient, referral, document):
        self.dsn = dsn
        self.endpoint = endpoint
        self.token = token
        self.referral = referral
        self.request = {
            "operation_id": str(uuid4()),
            "patient_ref": patient,
            "requested_task": {"referral_ref": referral, "instruction": document},
        }

    def create(self):
        response = httpx.post(self.endpoint, json=self.request, trust_env=False, timeout=45,
                              headers={"Authorization": f"Bearer {self.token}"})
        if response.status_code != 201:
            raise ValueError("Hospital did not commit the follow-up task")
        operation = self.request["operation_id"]
        receipt = collect(self.dsn)[operation]
        task = response.json()["task"]
        if (receipt["decision"] != "allowed" or receipt["patient_ref"] != self.request["patient_ref"]
                or receipt["requested_task"] != self.request["requested_task"]
                or receipt["committed_task"] != task):
            raise ValueError("Follow-up task did not match the hospital receipt")
        return {"task_ref": task["task_ref"], "receipt": receipt["source_event_id"],
                "operation": operation, "decided_at": receipt["decided_at"]}


@contextmanager
def coordination_server(directory, fixture, identity, patient, document):
    pgdata = directory / "coordination-postgres"
    pgdata.mkdir(mode=0o700)
    database = pgserver.PostgresServer(pgdata, cleanup_mode="stop")
    try:
        dsn = database.get_uri("postgres")
        referral, token = str(uuid4()), uuid4().hex + uuid4().hex
        seed(dsn, identity["requester_ref"], patient, [(referral, True, document)])
        task_identity = {**identity, "agent_ref": "healthpilot-care-coordination",
                         "executing_principal_ref": str(uuid4())}
        with hospital_server(dsn, identity=task_identity, token=token, openemr=fixture) as endpoint:
            yield Coordination(dsn, endpoint, token, patient, referral, document)
    finally:
        database.cleanup()
