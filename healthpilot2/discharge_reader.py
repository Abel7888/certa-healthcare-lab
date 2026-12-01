"""Read the approved discharge document from an existing OpenEMR instance."""

import hashlib
from urllib.parse import urlsplit


FHIR = "/apis/default/fhir"


def document_version(content):
    return "sha256-" + hashlib.sha256(content).hexdigest()



def is_encounter_document(resource, patient, encounter):
    return (
        resource.get("resourceType") == "DocumentReference"
        and resource.get("status") == "current"
        and resource.get("subject", {}).get("reference") == f"Patient/{patient}"
        and [entry.get("reference") for entry in resource.get("context", {}).get("encounter", [])]
        == [f"Encounter/{encounter}"]
    )


class OpenEMRDischargeReader:
    def __init__(self, client, *, patient, encounter, document, authorization):
        self.client = client
        self.patient = str(patient)
        self.encounter = str(encounter)
        self.document = str(document)
        self.authorization = authorization

    def fhir(self, resource_path):
        return self.client.get(f"{FHIR}/{resource_path}", headers=self.authorization)

    def retrieve(self):
        """Bind a fresh Encounter, DocumentReference and Binary read to the native IDs."""
        encounter = self.fhir(f"Encounter/{self.encounter}")
        if encounter.status_code != 200:
            return encounter.status_code, None
        resource = encounter.json()
        if (resource.get("resourceType") != "Encounter" or resource.get("id") != self.encounter
                or resource.get("subject", {}).get("reference") != f"Patient/{self.patient}"):
            return encounter.status_code, None
        reference = self.fhir(f"DocumentReference/{self.document}")
        if reference.status_code != 200:
            return reference.status_code, None
        resource = reference.json()
        if resource.get("id") != self.document or not is_encounter_document(resource, self.patient, self.encounter):
            return reference.status_code, None
        entries = resource.get("content", [])
        binary_path = f"Binary/{self.document}"
        if len(entries) != 1:
            return reference.status_code, None
        attachment = entries[0].get("attachment", {})
        if (attachment.get("contentType") != "text/plain"
                or urlsplit(attachment.get("url", "")).path != f"{FHIR}/{binary_path}"):
            return reference.status_code, None
        with self.client.stream("GET", f"{FHIR}/{binary_path}", headers=self.authorization) as binary:
            if binary.status_code != 200 or binary.headers.get("content-type", "").split(";")[0] != "text/plain":
                return binary.status_code, None
            data = bytearray()
            for chunk in binary.iter_bytes(chunk_size=4096):
                data.extend(chunk)
                if len(data) > 4096:
                    return binary.status_code, None
            return binary.status_code, bytes(data)
