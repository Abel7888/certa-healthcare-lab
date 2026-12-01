"""Start the private synthetic discharge API with a persistent decision journal."""

import os
from pathlib import Path
from threading import Event
from uuid import UUID

import httpx

from healthpilot2.discharge_reader import OpenEMRDischargeReader
from healthpilot2.hospital import hospital_server
from healthpilot7.discharge import DischargeCase, pilot_secret, private_origin


def main():
    case = DischargeCase.from_environment()
    journal = Path(os.environ["HP7_HOSPITAL_JOURNAL"])
    openemr_origin = private_origin(os.environ["HP7_OPENEMR_ORIGIN"])
    openemr_token = pilot_secret("HP7_OPENEMR_TOKEN")
    if openemr_token == case.token:
        raise ValueError("Use separate OpenEMR and Hospital API credentials")
    identity = {"hospital_ref": "synthetic-hospital", "requester_ref": case.staff_oid,
                "agent_ref": "synthetic-discharge-reader"}
    with httpx.Client(base_url=openemr_origin, trust_env=False, timeout=5) as client:
        reader = OpenEMRDischargeReader(
            client, patient=UUID(os.environ["HP7_OPENEMR_PATIENT"]),
            encounter=UUID(os.environ["HP7_OPENEMR_ENCOUNTER"]),
            document=UUID(os.environ["HP7_OPENEMR_DOCUMENT"]),
            authorization={"Authorization": f"Bearer {openemr_token}"},
        )
        with hospital_server(journal, openemr=reader, assigned=case.assigned, document=case.document,
                             identity=identity, token=case.token,
                             bind=("::", int(os.environ.get("PORT", "8080"))), include_receipt=True):
            print("Private synthetic Hospital API is listening.", flush=True)
            Event().wait()


if __name__ == "__main__":
    main()
