# Healthcare merge execution and pilot connection handoff

Checkpoint: November 29, 2026 (America/New_York).
Status: all twelve reviewed PRs merged into main in the recorded order; ready for pilot integration. Hosted deployment and acceptance remain unverified.
The hospital enforces access; Certa reports and retrospectively assesses independent evidence. Unknown histories remain append-only. This merge is not a deployment or healthcare compliance certification.

## Deployment preflight
Authenticated Railway inspection verified auto-deploy disabled for Web, API Gateway, Registry, Reporting, Risk and Correlation on main, and Policy Engine on pilot/policy-engine-a65c9e0 in gentle-insight/production. No settings were changed.
The separate historical alluring-emotion/production environment (project 29e0030e-25ff-4488-8dbf-f923d1fc4ce7, environment 1a0054b9-d1bf-4dea-8071-9518b1c0fc00) opened successfully in an authenticated browser and showed an empty architecture with no services. This resolves the handoff's previously unverified historical project.
Inspected Certa main workflows use PR/manual verification triggers, with no push deployment jobs. None of the twelve reviewed slices changes workflow/action definitions. External trigger settings are point-in-time observations; recheck before future merges.

## Merge verification
All twelve reviewed heads and their original diffs were captured before merging. Each child was retargeted only after its parent reached main. Retargeted changes were compared to the reviewed slice. Refreshed Devin Review statuses were allowed to complete. GitHub merge commits preserve tested SHAs and branches.
Existing main documentation about the shared synthetic case in docs/technical-work-plan.md was preserved, so the healthcare main tree can differ from older tested heads by that pre-existing documentation. Executable changes and reviewed patches remain unchanged.
The supplied disposable test results were reused; this session did not independently rerun the hospital/security/finance suites and does not count source checks as hosted acceptance.

All twelve final head statuses report Devin Review success. Each reviewed head is reachable from its repository's main; final PR records show merged=true and base=main. No executable file was edited during this merge session. Branches and fixture pins were retained.

## Exact ordered merge receipts

| PR | Preserved reviewed head | Merge commit |
| --- | --- | --- |
| [certa-enterprise-lab#48](https://github.com/Abel7888/certa-enterprise-lab/pull/48) | `83fdbf78ff00926bdb52c9c852db5cc369b4d689` | `722584323e047f11c44e52c8b751f93a3eb58176` |
| [certa#86](https://github.com/Abel7888/certa/pull/86) | `f9b4145c569dc42813f5f3a638d79f0cd2050dfc` | `e89f717709f83c233de44c6a0b591c1b9fa26357` |
| [certa-healthcare-lab#1](https://github.com/Abel7888/certa-healthcare-lab/pull/1) | `1eee472f95cfc2bac538c1d74c9121b9dc4456f3` | `37f92c0b0e58bbbe9e3d12f1f1195ab2f6f0ebb9` |
| [certa#87](https://github.com/Abel7888/certa/pull/87) | `9b6884e0b9e9ae5353914fa0a4a7aa91a102a14f` | `02960f8cbc5fef9f787e3f199f15e84eea65854e` |
| [certa-healthcare-lab#3](https://github.com/Abel7888/certa-healthcare-lab/pull/3) | `5c1befeb2be6eba38992d4e674f32131aff5f291` | `44024fbdaae9da9dd0c1b15d7c1e213146c8461d` |
| [certa#88](https://github.com/Abel7888/certa/pull/88) | `a2728ecfc76fa556272a9df56af75e537ad9c6d9` | `2ee26af903c2b978c66a950bf4944f65d0d4f6d2` |
| [certa-healthcare-lab#5](https://github.com/Abel7888/certa-healthcare-lab/pull/5) | `683623cabc97a69fc7be9ae884ed7215af2c9812` | `13d4d0527e14a37048ea854de201f0d3a6f39c38` |
| [certa#89](https://github.com/Abel7888/certa/pull/89) | `191b242a553e0acee91bd5e4530ed0e06b398a42` | `3614d64298ffcfab8a4512188a1b43a93307d4c0` |
| [certa-healthcare-lab#6](https://github.com/Abel7888/certa-healthcare-lab/pull/6) | `880ad7d47c19ac276f911f09570b7f8fa5c873c8` | `20f45833050983b223241f24d1d6513e86d98394` |
| [certa-healthcare-lab#7](https://github.com/Abel7888/certa-healthcare-lab/pull/7) | `e0003a2e32fa5c95349b29378391dd2f7c8a3004` | `92a85d7db1d942d1d5db8058cdb9adcfd044ba5c` |
| [certa-healthcare-lab#9](https://github.com/Abel7888/certa-healthcare-lab/pull/9) | `9cfe8d22044ec01cf4c0dde047c2b54d79bd15b8` | `141ececd3f8b92d46b6a2a56107a6437eab41fa9` |
| [certa#90](https://github.com/Abel7888/certa/pull/90) | `cc377782c4694ce02b0a000e5fcf7c931c790049` | `bf7bdb44996115e3f5980621389886f577560ad3` |

## Implementation release heads

| Repository | Implementation main head |
| --- | --- |
| Certa | `bf7bdb44996115e3f5980621389886f577560ad3` |
| Healthcare lab | `141ececd3f8b92d46b6a2a56107a6437eab41fa9` |
| Enterprise fixture | `722584323e047f11c44e52c8b751f93a3eb58176` |

This handoff update is documentation-only and follows the healthcare implementation merge. Its commit is separate from the implementation release head above. Earlier executable and documentation-successor pins remain in the original acceptance records.

## Reusable capabilities now on main

Certa owns healthcare observation/source contracts, scoped API and Python SDK reporting, exact Action/fingerprint correlation, patient-scope and document/referral/task/booking assessments, append-only evidence histories, reviewer identity/owner context, separate runtime/hospital Activity badges and counts, and safe login-validation rendering. These are source-integrated capabilities, not a claim of deployment or universal healthcare-system compatibility.

The healthcare lab owns OpenEMR/MariaDB integration, synthetic hospital cases, authoritative PostgreSQL task/booking/receipt/outbox state, the three separately scoped executor rehearsals and local independent collection paths. The preserved enterprise H1 fixture remains a pinned dependency through H1_LAB_ROOT. Do not mix finance and healthcare deployment bindings.

The hospital applies the demonstrated access and booking controls. Certa's retrospective assessments do not enforce those calls. Manual synthetic principal mappings do not prove live Entra discovery or token compatibility. The deterministic rehearsal made zero model calls. Correct denials and incomplete evidence do not automatically imply Findings.

## Migration prerequisites and rollback — not executed

- Verify existing RLS role bootstrap at 021 and finance revision 060. The healthcare chain is 060 -> 061 -> 062 -> 063, with one head: sources/policies/evidence, document approval, then referral approval. H3, H4 and the Activity/login fix add no further Certa migration.
- Before any separately authorized rollout, verify actual hosted revisions, prove an isolated restore, establish recoverable PostgreSQL/ClickHouse/queue and hospital DB/attachment/checkpoint recovery points, migrate once, then verify compatible application readiness before enabling writers.
- The tested Certa #89 executable `191b242a553e0acee91bd5e4530ed0e06b398a42` is the recorded application rollback for #90 on schema 063. Preserve evidence; populated healthcare history blocks destructive downgrades. Do not restore over accepted records or replay hospital business operations as a substitute for recovery.

## Pilot-connection agent: next gates

1. Read this checkpoint, the [release manifest](docs/h4-0-release.md), [H4.1 executor record](docs/h4-1-three-executors.md) and [hosted readiness matrix](docs/h4-0-hosted-readiness.md). Confirm the actual portal PR/build separately. Portal healthpilot3 is distinct from product H3; portal PR #8 and other non-sequence PRs were not merged by this task. The earlier portal result used simulated OpenEMR responses; its real OpenEMR browser acceptance and exact portal-to-Certa healthpilot4 linkage are not established by these merges.
2. Verify the selected Azure topology, private routing, immutable builds, named owners and cost approval. Preserve the existing finance environment. Do not provision or deploy merely because the source merge is complete.
3. Verify staff and each executor's real Entra tokens: issuer, tenant, audience, signature/JWKS rollover, expiry, roles, wrong-role denial and revocation behavior. Verify agent, requester, owner and action-time identity provenance in the dedicated Certa workspace.
4. Establish independently operated hospital evidence collection with separate read-only custody, per-agent source credentials, durable checkpoints, idempotent delivery and restart/lag verification. Match each receipt to the exact Action and fingerprint; preserve unknown caller outcomes and earlier assessment snapshots.
5. Prove backup/restore and reconciliation across OpenEMR/MariaDB/attachments, hospital PostgreSQL, Certa PostgreSQL/ClickHouse and relevant queue/checkpoints. Verify least-privilege reviewer access, HTTPS sessions, foreign-tenant rejection and browser/API agreement after reload.
6. After the necessary environment authorization and readiness checks, start with one supervised synthetic assigned-patient read and unrelated-patient denial; then the same-case task and duplicate-safe booking. Confirm one committed task and one active booking using independent hospital evidence. Record actual policy/source revisions and deployment/acceptance separately. Show Investigations only with a verified linked Finding.

## Lessons and future pilot record

Confirmed engineering lessons: keep runtime outcome, hospital outcome, evidence delivery and assessment distinct; reconcile lost responses with original operation IDs; append evidence-driven assessments without rewriting unknown history; bind approved OpenEMR content by its actual digest; distinguish three workflow steps from three independently attributable executors.

No new connected/hosted pilot result was produced in this merge session. Append each future lesson with environment/build/schema, expected versus actual result, case/operation/Action/fingerprint/receipt/assessment references, classification (product defect, integration, operator tooling, validation gap or enhancement), owner, issue/PR and re-verification. Keep credentials and clinical text out of Git.

No deployment, migration, credential/grant change, paid workload, agent run, business replay or historical evidence alteration was performed. Earlier rehearsal records below are retained as historical evidence.

---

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
