# Healthcare pilot technical work plan

**Demo target** · In the Hospital Operations Portal, run one fictional discharge case through Patient Services, Care Coordination and Scheduling. Show the unrelated-patient denial separately. In Certa, open the matching action and trace the requester, executor, owner, applicable authority, policy assessment and hospital receipt. Rehearse a delayed receipt so reviewers can see evidence move from pending to linked.

[README](../README.md) defines what the pilot should prove. [Architecture](pilot-architecture.md) defines the design. This plan defines the work and the checks for each change. The `healthpilot*` labels belong to this lab. Certa platform tasks retain their own labels.

## Pilot delivery sequence

1. **Hospital experience (`healthpilot3`, `healthpilot5`, `healthpilot6`).** Build one staff worklist and discharge case. Start with the Patient Services read and receipt timeline. Then connect Care Coordination and Scheduling to the same case and show the committed task, appointment and receipts. Keep the unrelated-patient test under Pilot scenarios.
2. **Governance evidence (`healthpilot4`).** Show the exact Certa Action only once it matches the independently collected hospital receipt. Verify requester, executor, owner, policy revision and the preserved unknown assessment when evidence arrives.
3. **Private hosted pilot (`healthpilot7`).** Use an isolated Azure pilot environment and a dedicated Certa healthcare workspace. Verify staff sign-in, distinct agent identities and independently operated hospital receipt collection. Complete the remaining two-tab acceptance here. Local WSL troubleshooting is optional.
4. **Rehearsal and recording (`healthpilot8`).** Run the whole synthetic journey from the hosted portal. Verify the unrelated-patient denial and one active booking after replay. Open the corresponding Certa Actions and record after both UIs agree. Briefly show the approved fictional discharge document in OpenEMR when a demo reviewer has access. The portal’s Clinical source record shows the OpenEMR source and approved attachment version alongside the matching hospital receipt.

The local OpenEMR browser acceptance covered the two Patient Services scenarios. The three-agent journey passed in a disposable backend rehearsal. Portal task and booking controls, integrated two-tab evidence acceptance and hosted verification remain open.

## Phase reference

| Task | Implement | Pass when |
| --- | --- | --- |
| **healthpilot1 · Local scaffold and fixture** | Add Docker Compose for FastAPI, OpenEMR with MariaDB, and separate lab PostgreSQL. Add API health/readiness and a repeatable seed for two fictional patients, one staff assignment, one discharge encounter and one approved instruction. Document startup, reset and verification. | Services become ready. Seeding twice produces the same fixture references and counts. Both patients exist and only the intended patient has the assignment. |
| **healthpilot2 · Patient scope and receipts** | Use a local test identity and one assigned patient. Bind the discharge-read endpoint to the encounter, document and digest of the approved OpenEMR Binary payload. Persist allow and deny receipts before responding. | The assigned read returns only approved fields. An unrelated request yields a generic denial with no patient details. Each decision has its own verifiable hospital receipt. See the [disposable rehearsal](../HANDOFF.md). |
| **healthpilot3 · Patient Services and portal** | Add a bounded LangGraph workflow and the Hospital Operations Portal with case selection, run status, output and receipt views. Keep authorization inside the API and carry the case reference and a stable operation ID through dispatch. | Both patient-read scenarios run from the portal. A successful workflow run can display a denied business operation accurately. Portal and receipt references match. |
| **healthpilot4 · First Certa evidence and assessment** | Register Patient Services and its owner. Publish runtime observations and independently publish hospital receipts from the audit outbox. Integrate the verified Certa contract and patient-scope assessment. | The exact allowed and denied actions link to their respective receipts. The assessment distinguishes authorization from successful boundary enforcement. Delayed delivery changes pending evidence to linked without duplicating the action. |
| **healthpilot5 · Care Coordination** | Add the follow-up task workflow and bind it to the same patient, approved instruction hash and active referral. Persist the task and receipt in one lab PostgreSQL transaction. The disposable reviewer procedure is in the [healthpilot5 handoff](healthpilot5-handoff.md). | One eligible referral creates one task. Wrong patient, missing or inactive referral, and unapproved or changed instruction yield no task. Replay returns the original task and conflicting reuse is rejected. Certa links the independently reported receipt to the Action and preserves the earlier unknown assessment. |
| **healthpilot6 · Scheduling** | Commit the booking, slot reservation, receipt and audit-outbox event in one PostgreSQL transaction. Enforce one active booking per referral and one booking per slot. See the [Healthpilot6 handoff](healthpilot6-handoff.md). | Eligible booking succeeds. A missing prerequisite yields no booking. Replay and competing requests preserve booking constraints. A lost response triggers reconciliation of the original operation. Certa shows the appointment, related attempts, scoped hospital booking count and both assessment snapshots. |
| **healthpilot7 · Azure and Entra** | Deploy to an isolated pilot environment. Add Entra staff sign-in, distinct workload identities and private access to the FHIR server and database. Verify the registered identity mappings in Certa. | Staff can sign in. Each agent can invoke only its permitted operation. The next request after grant revocation is denied. The Certa action identifies the verified staff requester and executor. |
| **healthpilot8 · Recording acceptance** | Reset the fixture, rehearse both UIs, and verify the successful journey, the denied read and delayed evidence. Capture the specific case, action, receipt and assessment references used in the demo. | The recording follows the same case across both tabs. Every displayed policy result has a verified source. Show Investigations only if the Finding and its evidence links are verified. |

The phase labels below identify the original work items. The delivery sequence above groups portal work and carries the outstanding two-UI acceptance into the private hosted rehearsal.

## `healthpilot 1.0` · OpenEMR baseline

- Record the [enterprise lab PR #48 review snapshot](https://github.com/Abel7888/certa-enterprise-lab/tree/83fdbf78ff00926bdb52c9c852db5cc369b4d689/healthcare) as the source. Use the full commit SHA `83fdbf78ff00926bdb52c9c852db5cc369b4d689` as the reference, record the exact Compose image versions from that snapshot, and keep upstream history in its source repository.
- Identify the minimum reusable setup in the snapshot’s `healthcare/compose.yml`, `healthcare/openemr.py` and fixture instructions. Keep healthcare lab changes in this repo. Use only the OpenEMR/MariaDB pieces needed for the local FHIR integration.
- Define the storage split. The lab repo holds the synthetic fixture and seed script. OpenEMR holds the two fictional patients, encounter and discharge document in its clinical store. Lab PostgreSQL holds staff assignments, grants, workflow state and receipts.
- Record the rehearsal baseline precisely. The authenticated assigned-patient call read a FHIR `Patient` resource. The unrelated-patient call was denied before it reached OpenEMR.
- Identify the smallest discharge integration for `healthpilot2`. Seed one approved discharge document tied to Patient A and the encounter. Verify the pinned FHIR document and content read path. Bind the exact document to the hospital approval record, retrieve it through the Hospital API, and keep its text out of Certa evidence.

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

**Current slice** · Make the discharge worklist and case timeline usable in the portal before adding task and booking controls.
