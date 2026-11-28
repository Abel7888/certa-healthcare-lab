# Healthcare pilot technical work plan

**Demo target** · In the Hospital Operations Portal, run one fictional discharge case through Patient Services, Care Coordination and Scheduling. Show the unrelated-patient denial separately. In Certa, open the matching action and trace the requester, executor, owner, applicable authority, policy assessment and hospital receipt. Rehearse a delayed receipt so reviewers can see evidence move from pending to linked.

[README](../README.md) defines what the pilot should prove. [Architecture](pilot-architecture.md) defines the design. This plan defines the work and the checks for each change. The `healthpilot*` labels belong to this lab. Certa platform tasks retain their own labels.

## Build order

| Task | Implement | Pass when |
| --- | --- | --- |
| **healthpilot1 · Local scaffold and fixture** | Add Docker Compose for FastAPI, HAPI FHIR R4 and PostgreSQL. Add API health/readiness and a repeatable seed for two fictional patients, one staff assignment, one discharge encounter and one approved instruction. Document startup, reset and verification. | Services become ready. Seeding twice produces the same fixture references and counts. Both patients exist and only the intended patient has the assignment. |
| **healthpilot2 · Patient scope and receipts** | Add case grants and the discharge-read endpoint. Bind requests to the executing identity and assigned case. Read only approved fields from the matching FHIR version. Persist allow and deny receipts before responding. Use local test identities for this slice. | The assigned read returns only approved fields. An unrelated or revoked grant yields a generic denial with no patient details. Each attempt has its own verifiable hospital receipt. |
| **healthpilot3 · Patient Services and portal** | Add a bounded LangGraph workflow and the Hospital Operations Portal with case selection, run status, output and receipt views. Keep authorization inside the API and carry the case reference and a stable operation ID through dispatch. | Both patient-read scenarios run from the portal. A successful workflow run can display a denied business operation accurately. Portal and receipt references match. |
| **healthpilot4 · First Certa evidence and assessment** | Register Patient Services and its owner. Publish runtime observations and independently publish hospital receipts from the audit outbox. Integrate the verified Certa contract and patient-scope assessment. | The exact allowed and denied actions link to their respective receipts. The assessment distinguishes authorization from successful boundary enforcement. Delayed delivery changes pending evidence to linked without duplicating the action. |
| **healthpilot5 · Care Coordination** | Add the follow-up tool and workflow step. Bind the task to the same patient, approved instruction version and existing active referral. Persist a unique task and its receipt, and show them in the portal. | An eligible referral creates one task. Mismatched or inactive referrals produce no task. Replay returns the original result. Certa links the task to its source and hospital receipt once the applicable assessment contract is verified. |
| **healthpilot6 · Scheduling** | Add slot eligibility and booking. Commit the booking, receipt and audit event together. Enforce one active booking per referral and one booking per slot. Display the appointment and a hospital-side booking count. | Eligible booking succeeds. A missing prerequisite yields no booking. Replay and competing requests preserve the booking constraints. Certa can reconcile the booking with its receipt and the scoped hospital count. |
| **healthpilot7 · Azure and Entra** | Deploy to an isolated pilot environment. Add Entra staff sign-in, distinct workload identities and private access to the FHIR server and database. Verify the registered identity mappings in Certa. | Staff can sign in. Each agent can invoke only its permitted operation. The next request after grant revocation is denied. The Certa action identifies the verified staff requester and executor. |
| **healthpilot8 · Recording acceptance** | Reset the fixture, rehearse both UIs, and verify the successful journey, the denied read and delayed evidence. Capture the specific case, action, receipt and assessment references used in the demo. | The recording follows the same case across both tabs. Every displayed policy result has a verified source. Show Investigations only if the Finding and its evidence links are verified. |

`healthpilot1` through `healthpilot3` can run locally against the synthetic fixture. `healthpilot4` is the first standalone two-UI demo and the integration gate before extending the journey.

## Lab and Certa handoff

- **Healthcare lab owns** the portal, synthetic fixtures, agent workflows, Hospital API decisions, receipts and audit adapter.
- **Certa platform owns** producer enrollment, supported healthcare reporting contracts, identity bindings, evidence linking, assessment behavior and the governance UI. Confirm the implemented contracts with the platform agent before wiring live reporting.
- **Exchange one compact contract example.** Include the case reference, operation ID, agent and requester references, action kind, outcome and receipt ID. Pin any relevant schema, source-profile and policy revisions. Keep clinical text and credentials out of evidence payloads.
- **Verify the sources separately.** The hospital decides during the call. Runtime and hospital producers report separately. A record remains pending when evidence is missing, and a denied operation does not automatically create a Finding.

## Coding handoff

Work on one task at a time. Read its row and the relevant architecture section. Inspect the files and contracts needed for that task. Reuse existing code. Keep local regression runs deterministic and independent of model calls. After each change, report the files changed, the commands run, what passed and any open dependency.

**Start with `healthpilot1`.** Deliver Compose, readiness checks, repeatable seed and short run instructions. Verify the two-patient fixture and its assignment. Add discharge access checks and receipts in `healthpilot2`.
