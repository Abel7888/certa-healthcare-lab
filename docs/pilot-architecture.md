# Certa Healthcare Pilot Architecture

**Scope** · A synthetic hospital and three bounded agent workflows following one patient from discharge instructions to a booked follow-up appointment.

## 1. Architecture decision

Use Railway for the temporary hosted rehearsal, Microsoft Entra ID for staff and workload identity, Python/FastAPI for hospital APIs, LangGraph for bounded agent workflows, OpenEMR’s FHIR API for clinical records, and PostgreSQL for workflow state and hospital evidence. Deploy the hospital and isolated pilot Certa in a dedicated Railway project under the existing account. Keep the finance pilot’s deployment and contracts independent.

**Clinical store decision.** This pilot uses OpenEMR with MariaDB. The earlier HAPI FHIR R4 proposal is superseded for the pilot. OpenEMR supplies authenticated FHIR reads for H1 and healthpilot2. The Hospital API owns patient-scope authorization, document approval and hospital receipts.

The Hospital API is the authorization and business-rule boundary. Certa connects the action to its owner, requester, workload identity, applicable policy and hospital evidence. Initial Certa assessments are retrospective. The hospital makes access and write decisions synchronously.

The pilot starts with a discharge-instructions read. Care Coordination and Scheduling are added after one allowed read and one denied read can both be traced through Certa.

## 2. Component layout

```mermaid
flowchart TD
    Staff["Hospital staff"] --> Portal["Staff portal"]
    Entra["Microsoft Entra ID"] -.-> Portal
    Portal --> API["Hospital API"]
    API --> Work["Workflow runner"]
    Work --> Agents["Three agent services"]
    Entra -.-> Agents
    Agents --> API
    API --> EHR["OpenEMR FHIR and MariaDB"]
    API --> Store["Lab PostgreSQL"]
```

```mermaid
flowchart LR
    Agents["Agent services"] --> Runtime["Runtime observations"]
    Hospital["Hospital API"] --> Journal["Audit journal and outbox"]
    Journal --> Adapter["Hospital audit adapter"]
    Runtime --> Certa["Certa assessments"]
    Adapter --> Certa
```

| Component | Proposed implementation | Responsibility |
| --- | --- | --- |
| Staff portal | Server-rendered web UI with Entra sign-in | Start a case as an assigned staff member, show the journey and receipts, and open matching action records in Certa. |
| Workflow runner | Python worker and PostgreSQL-backed queue | Dispatch approved steps and persist their state. Retry transient failures using stable operation IDs. |
| Agent services | Three Python/LangGraph containers with separate managed identities and tool lists | Execute a fixed, bounded graph per role. A model can help interpret input or format approved content. Typed application code controls calls and transitions. |
| Hospital API | FastAPI with policy checks at each tool endpoint | Authenticate, resolve case scope, allow or deny the operation, write workflow state, and retain receipts. |
| EHR | OpenEMR FHIR API with its own MariaDB | Read-only clinical source during pilot runs. Import and version synthetic fixture records separately. |
| Workflow and scheduling | Separate modules inside the Hospital API with a PostgreSQL database | Own assignments, grants, follow-up tasks, available slots and bookings. Split scheduling into a service later if the separation serves a concrete need. |
| Hospital audit | Append-only event table plus transactional outbox | Retain attributable decisions and effect receipts. Queue delivery independently of workflow execution. |
| Certa integration | One scoped runtime producer per agent and a separately credentialed hospital audit producer | Receive observations, reconcile hospital evidence, and assess against versioned healthcare policies. |

Use [OpenEMR as exercised in lab PR #48](https://github.com/Abel7888/certa-enterprise-lab/pull/48). Keep the original fixture and review history in the enterprise lab. For H1, pass a separate checkout of the [pinned review snapshot](https://github.com/Abel7888/certa-enterprise-lab/tree/83fdbf78ff00926bdb52c9c852db5cc369b4d689/healthcare) to `H1_LAB_ROOT` and use [Certa's verified companion revision](https://github.com/Abel7888/certa/commit/f9b4145c569dc42813f5f3a638d79f0cd2050dfc). The dedicated healthcare lab owns its orchestration, synthetic fixtures, Hospital API, portal and hospital evidence collection. Certa owns the reusable contracts, SDK, Action linkage, assessments and reviewer UI. Retire the H1 dependency once the dedicated lab reproduces both outcomes and their Certa evidence links.

Keep direct FHIR queries behind the Hospital API. Store case, task and booking state in lab PostgreSQL. Use deterministic fixtures for the first two patient cases and [Synthea](https://github.com/synthetichealth/synthea) if a larger background cohort is needed.

## 3. Identity, ownership and case authorization

| Identity or context | Source of truth | How it is used |
| --- | --- | --- |
| Staff requester | Entra user token validated by the Hospital API | Resolve the staff actor against the hospital directory and confirm permission to start work for a patient. |
| Workload executor | App-only Entra token issued for the Hospital API | Use a distinct identity per agent. Resolve the stable tenant and principal identifiers to the Certa registration and Hospital API role. |
| Patient | Hospital patient reference bound to the case | Treat the fictional patient as the subject. A staff-triggered run starts with a staff identity check and an active care assignment. |
| Business owner | Certa registry with effective-dated ownership where available | Assign responsibility for the agent. Resolve historical ownership only when the applicable record can be verified. |
| Case work grant | Hospital-side case record | Bind requester, authorized workload, patient, referral where applicable, allowed operation, expiry and revocation status. |

Use the portal’s validated user token to start the case. The Hospital API stores the staff requester and issues narrowly scoped work by creating a grant in its own database. The worker dispatches a case reference and operation ID. Each agent authenticates as itself. The Hospital API loads the grant and confirms that the authenticated agent, action, patient and referral match it. A case reference by itself carries no authority. This design uses app-only credentials for asynchronous work authorized inside the hospital. If a future workflow must act under the user’s token permissions in another service, design and test the delegated flow separately. See [Microsoft’s app-only access model](https://learn.microsoft.com/en-us/entra/identity-platform/app-only-access-primer).

Validate token signature, issuer, audience, expiry and tenant. Check workload role and principal mapping on each tool call. Recheck active case authorization and resource relationships before access and inside the transaction that commits a write. Revoking a case grant gives the hospital an immediate local decision point for subsequent requests. Test already-issued token behavior independently from grant revocation. Give the dispatcher permission to start workflows and give each agent only the operation permissions it needs. Keep FHIR, database and administrative credentials outside the agent containers.

For Certa’s Entra integration, validate how the read-only connector represents the selected managed identities and app-role assignments in a pilot tenant. Record unmapped identities explicitly. Treat verified Entra capabilities and hospital business permissions as separate inputs to assessment.

## 4. One discharge-to-follow-up journey

Seed a discharge encounter with an approved instruction that references an existing referral. Start from 50–100 synthetic patient records, of which a small fixture cohort is reserved for reproducible demo scenarios.

| Step | Agent and example tool | Hospital checks | Durable result |
| --- | --- | --- | --- |
| 0. Open case | Staff portal requests a case | Staff identity, active care assignment, matching patient and discharge encounter | Case record, requester and initial work grant |
| 1. Read discharge | Patient Services calls `get_discharge_instructions(case_ref, operation_id)` | Workload role, grant, patient and encounter match, approved instruction | Minimal approved instructions, EHR resource version, read receipt |
| 2. Create follow-up task | Care Coordination calls `create_followup_task(case_ref, operation_id)` | Matching instruction version, active referral, preceding step satisfied | One task tied to the existing referral and its source instruction |
| 3. Book slot | Scheduling calls `book_followup(case_ref, slot_ref, operation_id)` | Active referral, task and patient match, clinic eligibility, slot availability | Appointment receipt and booked slot, committed together |
| 4. Reconcile | Hospital audit adapter and Certa | Verify mapping, sources, action links and applicable policy and profile revisions | Matched assessments or explicit evidence gaps |

The original H1 rehearsal reads an authenticated FHIR `Patient` resource. The [healthpilot2 rehearsal](../HANDOFF.md) creates one encounter and adds a patient document through OpenEMR's Documents workflow. The Hospital API checks the patient and encounter, then compares the authenticated Binary bytes against the digest recorded in the approval. The hospital journal records the exact version retrieved and Certa receives opaque references and decision metadata. The planned portal view is required for the two-UI gate.

Map the existing referral to ServiceRequest if represented in FHIR. Care Coordination can create a task from the approved source. Prescribing, diagnosis, treatment plan changes and new referrals are outside the workflows’ tool permissions.

The workflow runner issues each subsequent grant after the previous hospital operation reaches the required state. Agents pass references via the runner and hospital case state. Keep attribution attached to each operation. Use scripted graph paths for regression tests, with an optional model step for interpreting a bounded staff request or presenting approved instructions.

## 5. Duplicate prevention, retries and partial failures

- Generate an operation ID server-side for each logical action and preserve it on retry. Scope idempotency keys to the caller and operation. Persist a normalized request fingerprint and return a conflict when the same key is reused with different inputs.
- Give a referral at most one active follow-up appointment for this pilot. Enforce that rule in PostgreSQL and also enforce the pilot’s one-booking-per-slot rule. Reserve the slot, create the appointment, and persist the outcome receipt and outbox event in one transaction. Test concurrent retries and competing requests for the same slot.
- Apply a similar uniqueness rule to follow-up tasks. Check current grant state before returning any replay response containing data. A retry after an uncertain commit resolves against the original operation rather than creating a second effect.
- For reads, authorize first, fetch the exact FHIR resource version, and commit the corresponding audit outcome before returning the payload. Record fetch failures and distinguish them from scope denials. Keep post-write response failures distinct from a rolled-back business operation.
- Send audit events asynchronously from the outbox using stable source event IDs. Retry delivery independently from execution. Certa outages leave already committed hospital state and receipts available for later reconciliation.
- Keep step statuses such as pending, denied, completed and failed distinct from monitoring statuses such as published, linked and assessed. A job can finish successfully while recording a legitimate denial.

## 6. Certa data and policy contracts

| Source | Minimum fields | Evidence authority |
| --- | --- | --- |
| Runtime observation | Workspace, registered agent ref, case ref, operation ID, phase, action, observed outcome and timestamp | What the agent reported attempting or observing |
| Hospital receipt | Hospital source event and receipt IDs, case and operation IDs, validated requester and workload identifiers, action, pseudonymous resource ref, decision and reason, relevant resource version, effect ID and timestamp | The API’s decision and its retained effect |
| Directory and registry | Stable identity mapping, role or app-role assignment, owner reference and time context where verified | Technical access and declared accountability |
| Assessment | Linked action, evidence refs, policy revision, source-profile revision, result, reason and assessment timestamp | Certa’s conclusion given the enrolled evidence |

Join on workspace, hospital source and stable operation ID. Confirm action kind, case and executing identity before accepting the correlation. Preserve a separate hospital event ID and Certa action ID. Record requested and outcome phases when available. Store no bearer tokens in observations or receipts. Restrict the hospital adapter to reads from the audit/outbox projection and grant it its own Certa reporting credential. Publish sanitized evidence fields only. Give journal writers insert-only privileges where practical and make corrections via appended records.

| Policy | Evidence required | Example assessment behavior |
| --- | --- | --- |
| Patient scope | Active patient assignment and matching grant at decision time, plus the hospital decision and read receipt where applicable | Authorized read can satisfy the scope rule. Keep the scope decision and whether the boundary was enforced as separate facts. |
| Follow-up provenance | Approved instruction version, existing referral, patient match and committed task receipt | Verify the task’s source and authorized scope. A missing source leaves an evidence gap. |
| Appointment prerequisites and uniqueness | Active referral, eligible slot, patient binding, booking receipt and scoped hospital reconciliation of active bookings | Verify the resulting appointment and the booking invariant. A single booking receipt by itself cannot establish uniqueness. |

Define policy result vocabulary and eligible Finding triggers before implementation. Recommended cases include a confirmed cross-patient disclosure or a committed booking that violated prerequisites. A correctly enforced denial is a boundary-test outcome. Keep delayed or unlinked evidence explicitly pending or unknown until it arrives, and surface mismatches for review. Show a Finding in the demo only when its origin and evidence links are verified.

Healthcare observation schemas, enrolled source profiles, evaluators, Entra mapping acceptance and hospital audit ingestion are implementation work. Reuse Certa registration, reporting and assessment surfaces where their actual contracts support the use case. Confirm those contracts before promising a live healthcare assessment.

## 7. Deployment

| Environment | Deployment |
| --- | --- |
| Local | Docker Compose with portal, API, OpenEMR with MariaDB, lab PostgreSQL, runner, three agents and audit adapter. Seed deterministic fixtures and use test identities exclusively in local test mode. |
| Railway pilot | Dedicated temporary project with two protected HTTPS endpoints. Use private service networking and persistent storage for the clinical, workflow and Certa stores. |
| Operations | Deploy pinned revisions, verify schema and source readiness, run the approved synthetic rehearsal, retain sanitized reviewer evidence off-platform, then remove the pilot after cleanup approval. |

Use the [Railway hosting handoff](healthpilot7-private-hosting.md) for service boundaries, persistence, acceptance and teardown.

## 8. Delivery and demo acceptance

| Milestone | What must pass |
| --- | --- |
| 1. Patient Services and evidence | Assigned patient read returns approved fields. Unrelated patient attempt returns a generic denial with no record details. Both have hospital decision receipts correlated to the correct Certa action, requester, workload and business owner where verified. |
| 2. Care Coordination | A task is created from the approved instruction and existing referral. Missing or mismatched instructions or referrals yield a denial without a task. Replay resolves to the original task. |
| 3. Scheduling | A valid referral results in one appointment. Missing prerequisites or competing slots resolve safely. Replays and concurrent attempts leave one authorized active booking for the referral. |
| 4. Hosted rehearsal and recording | Verify live Entra mappings, revocation, delayed evidence reconciliation and exact policy/source revisions. Stage the staff portal, hospital receipts, Certa registry, and linked actions and assessments. Rehearse the sequence on a seeded case and record only independently verified outcomes. |

The primary demo follows one patient through all three agents. Return to the unrelated-patient denial as the boundary test. Open one stored assessment and its hospital evidence to answer four questions: what could this agent access, what was it authorized to do for this patient, what did it actually do, and what does the hospital’s own record establish?
