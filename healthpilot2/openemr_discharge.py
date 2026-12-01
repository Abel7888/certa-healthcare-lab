"""Native OpenEMR setup and authenticated FHIR reads for the disposable document."""

import re
from pathlib import Path
from uuid import UUID

from healthcare import openemr

from healthpilot2.discharge_reader import (
    FHIR,
    OpenEMRDischargeReader,
    document_version as document_version,
    is_encounter_document,
)


FIXTURE = Path(__file__).with_name("discharge.txt")
SCOPE = ("openid api:oemr api:fhir user/Encounter.read user/encounter.write "
         "user/DocumentReference.read user/Binary.read")


class DischargeFixture(openemr.OpenEMR):
    # The pinned H1 fixture controls the local Compose stack and generated auth.
    def _authenticate(self, deadline):
        self._db("REPLACE INTO globals (gl_name, gl_index, gl_value) VALUES ('rest_api', 0, '1');")
        original_scope = openemr.SCOPE
        try:
            openemr.SCOPE = SCOPE
            super()._authenticate(deadline)
        finally:
            openemr.SCOPE = original_scope

    def fhir(self, resource_path, *, authenticated=True, **kwargs):
        headers = self.authorization if authenticated else {}
        return self.client.get(f"{FHIR}/{resource_path}", headers=headers, **kwargs)

    @property
    def authorization(self):
        return {"Authorization": f"Bearer {self.token}"}

    def seed_discharge(self):
        patient = self.native_patients[0]
        response = self.client.post(f"/apis/default/api/patient/{patient}/encounter",
                                    headers=self.authorization, json={
                                        "date": "2026-01-10", "onset_date": "2026-01-10", "class_code": "AMB",
                                        "reason": "Synthetic discharge", "pc_catid": 5,
                                        "facility_id": 3, "billing_facility": 3,
                                    })
        if response.status_code != 201:
            raise RuntimeError("OpenEMR encounter creation failed")
        encounter = response.json()["data"]
        if encounter["puuid"] != str(patient) or encounter["pid"] != 90001:
            raise RuntimeError("OpenEMR created the encounter for an unexpected patient")
        self.encounter = str(UUID(encounter["euuid"]))
        self._upload_and_tag(int(encounter["eid"]))
        result = self.fhir("DocumentReference", params={"patient": str(patient)})
        result.raise_for_status()
        matches = [
            row["resource"]["id"] for row in result.json()["entry"]
            if is_encounter_document(row["resource"], patient, self.encounter)
        ]
        if len(matches) != 1:
            raise RuntimeError("Expected exactly one discharge DocumentReference for the encounter")
        self.document = str(UUID(matches[0]))

    def _upload_and_tag(self, encounter):
        # The standard document POST returned 404 in the pinned image. Use the
        # patient chart's Documents upload and Tag to Encounter controls.
        self.client.get("/interface/login/login.php?site=default").raise_for_status()
        try:
            login = self.client.post("/interface/main/main_screen.php?auth=login&site=default", data={
                "authUser": "h1-fixture", "clearPass": self.env["HC_OPENEMR_PASSWORD"],
                "new_login_session_management": "1", "languageChoice": "1",
            }, follow_redirects=True)
            login.raise_for_status()
            route = "/controller.php?document&upload&patient_id=90001&category_id=3"
            form = self.client.get(route)
            form.raise_for_status()
            csrf = re.search(r'name="csrf_token_form"\s+value="([^"]+)"', form.text)
            if not csrf:
                raise RuntimeError("OpenEMR Documents upload form is unavailable")
            upload = self.client.post(route, data={
                "process": "true", "patient_id": "90001", "category_id": "3", "csrf_token_form": csrf[1],
            }, files={"file[]": (FIXTURE.name, FIXTURE.read_bytes(), "text/plain")})
            upload.raise_for_status()
            # Read only the fixture's native numeric ID for the chart's tag form.
            rows = self._db("""
                SELECT id FROM documents WHERE foreign_id=90001 AND name='discharge.txt' AND deleted=0;
            """).stdout.splitlines()
            if len(rows) != 2 or rows[0] != "id":
                raise RuntimeError("Expected one patient document uploaded through OpenEMR")
            document = int(rows[1])
            tag = self.client.post(
                f"/controller.php?document&tag&patient_id=90001&document_id={document}&process=true",
                data={"encounter_id": str(encounter), "csrf_token_form": csrf[1]},
            )
            tag.raise_for_status()
        finally:
            # Hospital reads use the OAuth bearer only.
            self.client.cookies.clear()

    def retrieve(self):
        return OpenEMRDischargeReader(
            self.client, patient=self.native_patients[0], encounter=self.encounter,
            document=self.document, authorization=self.authorization,
        ).retrieve()
