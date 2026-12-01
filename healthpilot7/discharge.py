"""Private discharge configuration shared by the two hosted pilot services."""

import json
import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx

from healthpilot2.hospital import DENIAL, READ_PATH, parse_request


def private_origin(value):
    url = urlsplit(value)
    if (url.scheme not in {"http", "https"} or not url.hostname
            or not url.hostname.endswith(".railway.internal") or not url.port
            or url.username is not None or url.path or url.query or url.fragment):
        raise ValueError("Use a Railway private service origin with an explicit port")
    return value


def pilot_secret(name):
    value = os.environ[name]
    if len(value) < 32 or not value.isascii() or not value.isprintable() or any(c.isspace() for c in value):
        raise ValueError(f"Invalid configuration for {name}")
    return value


@dataclass(frozen=True)
class DischargeCase:
    staff_oid: str
    assigned: str
    unrelated: str
    document: dict
    token: str = field(repr=False)

    @classmethod
    def from_environment(cls):
        patient, _, document = parse_request({
            "patient_ref": os.environ["HP7_ASSIGNED_PATIENT_REF"],
            "operation_id": str(uuid4()),
            "requested_document": json.loads(os.environ["HP7_APPROVED_DOCUMENT"]),
        })
        unrelated = str(UUID(os.environ["HP7_UNRELATED_PATIENT_REF"]))
        if patient == unrelated:
            raise ValueError("The assigned and unrelated synthetic patients must be distinct")
        return cls(str(UUID(os.environ["HP7_STAFF_OID"])), patient, unrelated, document,
                   pilot_secret("HP7_HOSPITAL_TOKEN"))


class DischargeDispatch:
    def __init__(self, case, endpoint):
        self.case = case
        self.endpoint = endpoint

    def read(self, scenario):
        patient = {"assigned": self.case.assigned, "unrelated": self.case.unrelated}[scenario]
        operation = str(uuid4())
        response = httpx.post(
            self.endpoint, headers={"Authorization": f"Bearer {self.case.token}"},
            json={"patient_ref": patient, "operation_id": operation, "requested_document": self.case.document},
            timeout=25, trust_env=False,
        )
        receipt = str(UUID(response.headers["X-Hospital-Receipt"]))
        body = response.json()
        if scenario == "unrelated" and response.status_code == 403 and body == DENIAL:
            return operation, receipt, None
        if scenario == "assigned" and response.status_code == 200 and isinstance(body, dict):
            text = body.get("follow_up")
            if (set(body) == {"document", "follow_up"} and body["document"] == self.case.document
                    and isinstance(text, str) and 0 < len(text) <= 256):
                return operation, receipt, text
        raise ValueError("Unexpected hospital decision")


def configured_dispatch():
    origin = os.environ.get("HP7_HOSPITAL_ORIGIN")
    if origin is None:
        return None
    return DischargeDispatch(DischargeCase.from_environment(), private_origin(origin) + READ_PATH)
