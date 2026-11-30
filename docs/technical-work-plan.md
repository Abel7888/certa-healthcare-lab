# Healthcare pilot technical work plan

**Demo target** · In the Hospital Operations Portal, run one fictional discharge case through Patient Services, Care Coordination and Scheduling. Show the unrelated-patient denial separately. In Certa, open the matching action and trace the requester, executor, owner, applicable authority, policy assessment and hospital receipt. Rehearse a delayed receipt so reviewers can see evidence move from pending to linked.

[README](../README.md) defines what the pilot should prove. [Architecture](pilot-architecture.md) defines the design. This plan defines the work and the checks for each change. The `healthpilot*` labels belong to this lab. Certa platform tasks retain their own labels.

## Delivery plan

The walkthrough follows one fictional patient in the Hospital Operations Portal. Briefly show the approved discharge document in OpenEMR, then follow the read, task and booking in the hospital portal and open the corresponding Actions in Certa.

| Phase | Current evidence | Remaining work and acceptance |
| --- | --- | --- |
| **healthpilot1 · Hospital foundation** | Standalone OpenEMR patient-scope rehearsal passed on Windows. One startup attempt timed out before a successful retry. | Verify repeatable startup and reset of the combined hospital stack in the pilot environment. |
| **healthpilot2 · Discharge read** | Approved synthetic attachment retrieval, unrelated-patient denial and receipts passed in the disposable rehearsal. | Repeat in the integrated case against the exact approved document version. |
| **healthpilot3 · Hospital worklist** | Both Patient Services scenarios passed through the earlier portal against real local OpenEMR. Worklist, timeline and clinical-source panel changes are drafted. | Verify the redesigned portal, matching receipt links and unrelated-patient result. |
| **healthpilot4 · Certa evidence links** | The opt-in portal wiring passed simulated response checks. Independent receipts and assessment history passed separately in backend rehearsals. | Verify exact portal-to-Certa Actions, fingerprints, receipts and preserved unknown assessments during hosted acceptance. |
| **healthpilot5 · Care Coordination** | Backend task creation and replay passed. The shared-case portal control passed its HTTP test using the existing Hospital API, real PostgreSQL and a simulated OpenEMR response. | Run from the worklist after an approved discharge read. Verify one committed task and its receipt, including the separate executor and task reporting. |
| **healthpilot6 · Scheduling** | Backend booking and portal HTTP replay passed. One task, booking and slot reservation remained after replay in the shared-case database. | Verify the receipt and replay from the hosted browser using live synthetic OpenEMR and each agent’s scoped Certa reporting. |
| **healthpilot7 · Private hosting and Entra** | One isolated Azure Linux VM with Docker Compose is proposed for the first walkthrough. Provisioning and live identity checks are pending. | Host the hospital simulator in isolated Azure, connect a dedicated Certa workspace, and verify staff sign-in, separate workload identities, independent collection and recovery. |
| **healthpilot8 · Rehearse and record** | Walkthrough defined. | Briefly show the fictional OpenEMR document. Run the three-agent journey and the denial scenario. Verify both UIs, exact evidence links and final reviewer sign-off before recording. |

**Work now** · Finish `healthpilot3`, `healthpilot5` and `healthpilot6` on one shared case. Carry the outstanding `healthpilot4` two-tab acceptance into `healthpilot7`. This avoids depending on another full Windows/WSL rehearsal.

## Phase reference

| Task | Implement | Pass when |
| --- | --- | --- |
| **healthpilot1 · Local scaffold and fixture** | Add Docker Compose for FastAPI, OpenEMR with MariaDB, and separate lab PostgreSQL. Add API health/readiness and a repeatable seed for two fictional patients, one staff assignment, one discharge encounter and one approved instruction. Document startup, reset and verification. | Services become ready. Seeding twice produces the same fixture references and counts. Both patients exist and only the intended patient has the assignment. |
| **healthpilot2 · Patient scope and receipts** | Use a local test identity and one assigned patient. Bind the discharge-read endpoint to the encounter, document and digest of the approved OpenEMR Binary payload. Persist allow and deny receipts before responding. | The assigned read returns only approved fields. An unrelated request yields a generic denial with no patient details. Each decision has its own verifiable hospital receipt. See the [disposable rehearsal](../HANDOFF.md). |
| **healthpilot3 · Patient Services and portal** | Add a bounded LangGraph workflow and the Hospital Operations Portal with case selection, run status, output and receipt views. Keep authorization inside the API and carry the case reference and a stable operation ID through dispatch. | Both patient-read scenarios run from the portal. A successful workflow run can display a denied business operation accurately. Portal and receipt references match. |
| **healthpilot4 · First Certa evidence and assessment** | Register Patient Services and its owner. Publish runtime observations and independently publish hospital receipts from the audit outbox. Integrate the verified Certa contract and patient-scope assessment. | The exact allowed and denied actions link to their respective receipts. The assessment distinguishes authorization from successful boundary enforcement. Delayed delivery changes pending evidence to linked without duplicating the action. |
| **healthpilot5 · Care Coordination** | Add the follow-up task workflow and bind it to the same patient, approved instruction hash and active referral. Persist the task and receipt in one lab PostgreSQL transaction. The disposable reviewer procedure is in the [healthpilot5 handoff](healthpilot5-handoff.md). | One eligible referral creates one task. Wrong patient, missing or inactive referral, and unapproved or changed instruction yield no task. Replay returns the original task and conflicting reuse is rejected. Certa links the independently reported receipt to the Action and preserves the earlier unknown assessment. |
| **healthpilot6 · Scheduling** | Commit the booking, slot reservation, receipt and audit-outbox event in one PostgreSQL transaction. Enforce one active booking per referral and one booking per slot. See the [Healthpilot6 handoff](healthpilot6-handoff.md). | Eligible booking succeeds. A missing prerequisite yields no booking. Replay and competing requests preserve booking constraints. A lost response triggers reconciliation of the original operation. Certa shows the appointment, related attempts, scoped hospital booking count and both assessment snapshots. |
| **healthpilot7 · Azure and Entra** | Deploy the simulator using the [first walkthrough hosting plan](#first-walkthrough-hosting-plan). Add Entra staff sign-in, distinct workload identities and private access to the FHIR server and database. Verify the registered identity mappings in Certa. | Staff can sign in. Each agent can invoke only its permitted operation. The next request after grant revocation is denied. The Certa action identifies the verified staff requester and executor. |
| **healthpilot8 · Recording acceptance** | Reset the fixture, rehearse both UIs, and verify the successful journey, the denied read and delayed evidence. Capture the specific case, action, receipt and assessment references used in the demo. | The recording follows the same case across both tabs. Every displayed policy result has a verified source. Show Investigations only if the Finding and its evidence links are verified. |

Use these original work items as acceptance criteria when reviewing the numbered plan.

## `healthpilot 1.0` · OpenEMR baseline

- Record the [enterprise lab PR #48 review snapshot](https://github.com/Abel7888/certa-enterprise-lab/tree/83fdbf78ff00926bdb52c9c852db5cc369b4d689/healthcare) as the source. Use the full commit SHA `83fdbf78ff00926bdb52c9c852db5cc369b4d689` as the reference, record the exact Compose image versions from that snapshot, and keep upstream history in its source repository.
- Identify the minimum reusable setup in the snapshot’s `healthcare/compose.yml`, `healthcare/openemr.py` and fixture instructions. Keep healthcare lab changes in this repo. Use only the OpenEMR/MariaDB pieces needed for the local FHIR integration.
- Define the storage split. The lab repo holds the synthetic fixture and seed script. OpenEMR holds the two fictional patients, encounter and discharge document in its clinical store. Lab PostgreSQL holds staff assignments, grants, workflow state and receipts.
- Record the rehearsal baseline precisely. The authenticated assigned-patient call read a FHIR `Patient` resource. The unrelated-patient call was denied before it reached OpenEMR.
- Identify the smallest discharge integration for `healthpilot2`. Seed one approved discharge document tied to Patient A and the encounter. Verify the pinned FHIR document and content read path. Bind the exact document to the hospital approval record, retrieve it through the Hospital API, and keep its text out of Certa evidence.

## First walkthrough hosting plan

For `healthpilot7`, the proposed first walkthrough uses one isolated Azure Linux VM with Docker Compose so the portal can run alongside the existing OpenEMR fixture. The earlier Azure Container Apps proposal is superseded for this walkthrough. Hosting has yet to be provisioned.

| Location | Services and access |
| --- | --- |
| Azure pilot VM | Run the Hospital Operations Portal, private Hospital API, Patient Services, Care Coordination, Scheduling and the hospital evidence collector. Expose one Entra sign-in-protected HTTPS URL for the portal. |
| Private services on the VM | Keep OpenEMR and MariaDB private for fictional clinical records. Keep PostgreSQL private for referrals, tasks, bookings and hospital receipts. |
| Hosted Certa | Connect a dedicated healthcare pilot workspace. Reviewers use the second browser tab to open the matching Actions, policies, assessments and evidence. |

### Hosted implementation handoff

Use the work in healthcare lab PR #13 as the portal baseline. Reuse the merged three-executor rehearsal in PR #9 for route-scoped dispatch, identities and independent receipts. Adapt the portal to call that orchestration for the assigned discharge, task and booking steps. Use the existing case, assignment, referral, task and slot constraints. Keep the blocked unrelated-patient request as a separate demo scenario. Keep approved clinical text in the hospital.

Prepare a Docker Compose deployment for an isolated Azure Linux VM, with a protected HTTPS endpoint for the hospital portal and private OpenEMR, databases and Hospital API. Build on the hosted readiness checklist in [h4-0-hosted-readiness.md](h4-0-hosted-readiness.md). Confirm the Azure subscription, resource group and budget before provisioning. Confirm deployed Certa compatibility, the dedicated synthetic healthcare workspace and separate reporting sources before connecting it. Keep finance and its evidence untouched.

For a disposable run, the local acceptance launcher supports `--shared-case`. Install `healthpilot5/requirements.txt` in the portal Python environment before enabling it. It reuses the existing three-actor source and policy setup and keeps each receipt check separate from the hospital operation. Capture the original booking Action before exercising replay, so both attempt receipts can be reviewed.

Acceptance requires two browser-reachable URLs and reviewer sign-in. Run the three steps from the portal on one fictional case, verify the separate denial and one active booking after retry, then match each exact Certa Action to its independent receipt. Verify Entra staff and executor provenance, policy revisions, preserved unknown assessments, collector isolation and recovery. Report local, hosted and recording acceptance separately.

## Shared synthetic case for all three agents

Use one resettable discharge case for the hospital portal. Reuse the existing discharge, coordination and booking fixtures. Keep one case reference throughout the journey and a separate operation ID for each action.

- **OpenEMR seed:** two fictional patients, the assigned patient’s discharge encounter and one approved discharge document. Record the SHA-256 of the retrieved document bytes for the approval check.
- **Lab PostgreSQL seed:** one synthetic staff assignment and case grant for the assigned patient, one active referral tied to the exact approved instruction, and one eligible follow-up slot. Start the happy path without a task or booking. The unrelated patient has no assignment under this case.
- **Patient Services** receives the case reference and reads the approved document through the Hospital API. **Care Coordination** uses the same case and existing referral to create the follow-up task. **Scheduling** uses the committed task, referral and eligible slot to create the booking. Resolve those inputs through the Hospital API.
- **Verify:** resetting and reseeding the disposable case creates no duplicates. The happy path produces one allowed read, one task and one active booking with their own hospital receipts. The unrelated-patient case is denied before any OpenEMR call. Certa receives scoped references, the document hash where applicable, outcomes and evidence identifiers. The discharge text stays in the hospital environment.

## Lab and Certa handoff

- **Healthcare lab owns** the portal, synthetic fixtures, agent workflows, Hospital API decisions, receipts and audit adapter.
- **Certa platform owns** producer enrollment, supported healthcare reporting contracts, identity bindings, evidence linking, assessment behavior and the governance UI. Confirm the implemented contracts with the platform agent before wiring live reporting.
- **Exchange one compact contract example.** Include the case reference, operation ID, agent and requester references, action kind, outcome and receipt ID. Pin any relevant schema, source-profile and policy revisions. Keep clinical text and credentials out of evidence payloads.
- **Verify the sources separately.** The hospital decides during the call. Runtime and hospital producers report separately. A record remains pending when evidence is missing, and a denied operation does not automatically create a Finding.

## Coding handoff

Work on one task at a time. Read its row and the relevant architecture section. Inspect the files and contracts needed for that task. Reuse existing code. Keep local regression runs deterministic and independent of model calls. After each change, report the files changed, the commands run, what passed and any open dependency.

**Current slice** · Run the portal’s three executor paths and the independent collector together against real synthetic OpenEMR and disposable Certa. Then repeat from the private hosted pilot with live Entra. The portal HTTP, PostgreSQL, collector permissions and Certa payload contracts have passed with simulated OpenEMR.
