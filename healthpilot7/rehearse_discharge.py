"""Rehearse portal dispatch with the pinned, disposable OpenEMR fixture."""

import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from starlette.testclient import TestClient

from healthpilot2.discharge_reader import document_version
from healthpilot2.hospital import hospital_server
from healthpilot2.rehearse import FIXTURE, load_pinned_h1, require
from healthpilot7.discharge import DischargeCase, DischargeDispatch
from healthpilot7.portal import Settings, create_app


class RehearsalIdentityProvider:
    """Test-only sign-in. The live Entra flow is checked separately."""

    def initiate_auth_code_flow(self, *_args, **_kwargs):
        return {"auth_uri": "/auth/callback?state=rehearsal&code=test", "state": "rehearsal"}

    def acquire_token_by_auth_code_flow(self, flow, query):
        require(query == {"state": flow["state"], "code": "test"}, "Unexpected test callback")
        return {"id_token": "rehearsal-only"}


class CountedReader:
    def __init__(self, fixture):
        self.fixture = fixture
        self.reads = 0

    def retrieve(self):
        self.reads += 1
        return self.fixture.retrieve()


def rehearse():
    load_pinned_h1()
    from healthpilot3.fixture import PortalDischargeFixture

    staff, assigned, unrelated = (str(uuid4()) for _ in range(3))
    document = {
        "encounter_ref": str(uuid4()),
        "document_ref": str(uuid4()),
        "version_ref": document_version(FIXTURE.read_bytes()),
    }
    case = DischargeCase(staff, assigned, unrelated, document, uuid4().hex)
    settings = Settings("https://portal.example", str(uuid4()), str(uuid4()), "Pilot.Staff", "test-only")
    claims = {
        "iss": settings.issuer, "tid": settings.tenant_id, "aud": settings.client_id,
        "exp": int(time.time()) + 600, "oid": staff, "roles": [settings.staff_role],
    }

    with TemporaryDirectory(prefix="certa-hp7-discharge-") as directory, PortalDischargeFixture() as fixture:
        fixture.seed_discharge()
        journal = Path(directory) / "decisions.sqlite"
        reader = CountedReader(fixture)
        options = {
            "openemr": reader, "assigned": assigned, "document": document,
            "identity": {"requester_ref": staff}, "token": case.token, "include_receipt": True,
        }

        with hospital_server(journal, **options) as endpoint:
            with patch("healthpilot7.portal.configured_dispatch",
                       return_value=DischargeDispatch(case, endpoint)):
                app = create_app(settings, RehearsalIdentityProvider(), lambda _token: claims)
            with TestClient(app, base_url=settings.origin, follow_redirects=False) as browser:
                headers = {"Origin": settings.origin}
                signed_out = browser.post("/discharge/assigned", headers=headers)
                require(signed_out.status_code == 403 and reader.reads == 0,
                        "Signed-out portal request reached the hospital reader")
                start = browser.get("/login")
                require(browser.get(start.headers["location"]).status_code == 303,
                        "The test staff session was not established")
                require("Read approved discharge instructions" in browser.get("/").text,
                        "The approved-case control is missing")
                denied = browser.post("/discharge/unrelated", headers=headers)
                require(denied.status_code == 403 and "Request denied" in denied.text and reader.reads == 0,
                        "Unrelated-patient request was not blocked before OpenEMR")
                allowed = browser.post("/discharge/assigned", headers=headers)
                require(allowed.status_code == 200 and "Discharge instructions available" in allowed.text
                        and reader.reads == 1, "Approved portal read failed")

        # Reopening the service exercises persistent journal initialization.
        with hospital_server(journal, **options), closing(sqlite3.connect(journal)) as connection:
            rows = connection.execute(
                "SELECT operation_record, upstream_status FROM decisions ORDER BY rowid"
            ).fetchall()
        require(len(rows) == 2, "Expected exactly two committed hospital decisions")
        for row, response, expected in zip(rows, (denied, allowed),
                                          (("denied", "not_requested", None), ("allowed", "confirmed", 200)),
                                          strict=True):
            raw, upstream = row
            record = json.loads(raw)
            require((record["decision"], record["openemr_read"], upstream) == expected,
                    "Hospital journal disagrees with the portal result")
            require(record["requester_ref"] == staff and record["operation_id"] in response.text
                    and record["source_event_id"] in response.text, "Portal receipt did not match the journal")
            print(json.dumps({
                "decision": record["decision"], "portal_http": response.status_code,
                "openemr_upstream_http": upstream, "openemr_read": record["openemr_read"],
                "operation_id": record["operation_id"], "hospital_receipt": record["source_event_id"],
            }), flush=True)


if __name__ == "__main__":
    rehearse()
