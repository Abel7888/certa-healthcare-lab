# Healthpilot2 discharge-read handoff

The [H4.0 release handoff](docs/h4-0-release.md) combines the reviewed H1–H3 pins and the single disposable discharge-to-booking check. The [hosted readiness proposal](docs/h4-0-hosted-readiness.md) records the open portal, identity, collector, recovery and reviewer gates.

The [H4.1 handoff](docs/h4-1-three-executors.md) covers the separate Patient Services, Care Coordination and Scheduling processes, scoped case handoffs, and per-executor evidence.

The [Healthpilot6 Scheduling handoff](docs/healthpilot6-handoff.md) covers H3 booking and reconciliation. The [Healthpilot5 Care Coordination handoff](docs/healthpilot5-handoff.md) covers the H2 task created from the approved discharge instruction.

The disposable lab runs one assigned-patient discharge read and one unrelated-patient denial. OpenEMR stores the fictional encounter and document. The Hospital API controls disclosure and writes the independent receipt. Certa links the reported operation to an Action and assesses the patient assignment and approved document version.

## Source pins

| Source | Revision |
|---|---|
| Enterprise lab H1 fixture | [`83fdbf78ff00926bdb52c9c852db5cc369b4d689`](https://github.com/Abel7888/certa-enterprise-lab/tree/83fdbf78ff00926bdb52c9c852db5cc369b4d689/healthcare) |
| Healthcare lab architecture parent | [`1eee472f95cfc2bac538c1d74c9121b9dc4456f3`](https://github.com/Abel7888/certa-healthcare-lab/commit/1eee472f95cfc2bac538c1d74c9121b9dc4456f3) |
| Certa H1 parent | [`f9b4145c569dc42813f5f3a638d79f0cd2050dfc`](https://github.com/Abel7888/certa/commit/f9b4145c569dc42813f5f3a638d79f0cd2050dfc) |
| Certa discharge companion | [`9b6884e0b9e9ae5353914fa0a4a7aa91a102a14f`](https://github.com/Abel7888/certa/commit/9b6884e0b9e9ae5353914fa0a4a7aa91a102a14f) |
| OpenEMR `7.0.3` | `sha256:978a4a2ff9652b3448053456756ae9a233c0035e554d6049f2e9b45d3b730ae3` |
| MariaDB `10.11` | `sha256:e5fe75b2b9de0eb9f6f9a4d9c97272fb3a7480e389ccd487a786bab2a12cc0d7` |
| Workflow | Python 3.11 and LangGraph 1.0.10, from the pinned H1 requirements |
| Approved synthetic payload | `sha256-a0744712b99b468df79d79a8876052310a38a2e7f07f7ae3bb2656a1526881e8` |

## OpenEMR representation

OpenEMR 7.0.3 creates the encounter through its standard REST API. The patient chart's Documents upload and Tag to Encounter controls store the text document and its encounter association. A standard REST document POST returned 404 in compatibility testing on this image. The setup uses a read-only disposable SQL lookup for the uploaded document's numeric tag-form ID. Authenticated FHIR `Encounter/{uuid}`, `DocumentReference/{uuid}` and `Binary/{uuid}` supply the retrieved patient, encounter, document and bytes.

The generic OpenEMR projection always reports `DocumentReference.meta.versionId = 1`. The lab approval pins the opaque document and encounter references and a SHA-256 version of the exact approved attachment bytes. The Hospital API computes that version from the authenticated Binary response before serving only the version references and the synthetic `follow_up` field. The journal retains the actual returned version when it differs from approval. Clinical text and native OpenEMR identifiers stay in the lab.

## Rehearse locally

Use a clean, separate checkout of the enterprise source pin and an editable Certa SDK installed from the companion pin. Set `H1_LAB_ROOT` to the enterprise checkout. Use a local Docker Unix socket and the lab root as the working directory.

```sh
python -m pip install -r "$H1_LAB_ROOT/healthcare/requirements.txt" -e "$CERTA_ROOT/packages/sdk-python"
python -m healthpilot2.rehearse
```

The rehearsal checks the allowlisted response and exact version, unrelated denial before any upstream request, missing and unapproved versions, invalid encounter and document references, and mismatched bytes. It deletes the temporary hospital journal and destroys the OpenEMR Compose volumes on exit.

The standalone disposable run passed under `PYTHONOPTIMIZE=1`. OpenEMR returned HTTP 401 without a bearer, and the Hospital API returned HTTP 200 and 403. The independent hospital journal recorded authenticated upstream HTTP 200 for the assigned read and no upstream request for the denial.

For the joint run, follow Certa's H1 disposable Redis, ClickHouse, Python and RLS setup. Set the following variables before running the Gateway verifier from Certa's API Gateway directory.

```sh
export H1_DISPOSABLE_STACK=1 APP_ENV=test
export H1_DISCHARGE_LAB_ROOT="/absolute/path/to/certa-healthcare-lab"
export H1_LAB_PYTHON="/absolute/path/to/lab/venv/bin/python"
export H1_DISCHARGE_VERSION="sha256-$(sha256sum "$H1_DISCHARGE_LAB_ROOT/healthpilot2/discharge.txt" | cut -d ' ' -f 1)"
python -u verify_healthcare_h1.py
```

The verifier prints `EVIDENCE` rows with observation IDs, Action IDs and fingerprints, assessment history, policy revision, independent hospital receipt IDs and document references. From Systems → synthetic agent → Activity, expand each discharge Action. Compare the IDs and document versions with the verifier, expand the earlier unknown assessment, and reload to verify the stored links.

Hosted Entra discovery and token compatibility, independently operated hosted hospital evidence collection and the hospital portal remain pending.
