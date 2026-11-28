# Certa Healthcare Lab

A synthetic hospital pilot for reviewing how AI agents access patient records, carry out approved work, and leave evidence that hospital staff and governance reviewers can verify.

## What the healthcare pilot should prove

**A hospital can let three agents help with discharge follow-up while keeping control over which patient they can access, what they can do, and how their actions are reviewed.** Follow one fictional patient from discharge instructions to a booked appointment. Then switch from the Hospital Operations Portal to the separate Certa healthcare workspace and reconstruct the same case.

| What the audience wants to know | Hospital Operations Portal | Certa |
| --- | --- | --- |
| **Did the agent access the right patient’s record?** | Patient Services retrieves only approved discharge information for the assigned patient. An unrelated-patient request is denied without exposing record details. | Open both actions and show the staff requester, executing identity, accountable owner, patient-scope policy and matching hospital decisions. |
| **Did the agent carry out an approved instruction?** | Care Coordination creates a follow-up task from an existing approved referral and shows the source instruction. | Trace the action to the approved instruction version, referral and receipt confirming task creation. |
| **Can staff trust the booking outcome?** | Scheduling books an eligible appointment. A repeat request leaves one active booking. | Match the booking action to its receipt. Use a hospital reconciliation record to verify that one active booking exists for the referral. |
| **Can a reviewer tell when evidence is incomplete?** | The hospital retains a receipt while delivery to Certa is delayed in a rehearsed scenario. | Show the pending evidence, then reopen the action once its receipt is linked. Show when the assessment became verifiable. |

## Architecture

The Hospital Operations Portal and Certa are separate signed-in UIs. Staff sign in to the portal through Microsoft Entra ID. A workflow runner dispatches Patient Services, Care Coordination and Scheduling as bounded Python/LangGraph workflows with distinct workload identities. The FastAPI Hospital API validates case grants and enforces access, referral and booking rules during each call. HAPI FHIR R4 serves synthetic clinical records. PostgreSQL stores workflow state, bookings, audit receipts and the delivery outbox. Build locally with Docker Compose before deploying to an isolated Azure environment.

Agent runtimes report what they attempted and observed. A separately credentialed hospital audit adapter submits hospital-side evidence. Certa matches these records using the shared case reference and operation ID, verifies attribution and evaluates the enrolled evidence retrospectively. The [full architecture](docs/pilot-architecture.md) describes identity, data contracts, retries, deployment and acceptance.

## What Certa is ready to build on

In the Northstar Customer Support walkthrough, two authorized reads had stored retrospective assessments. The unrelated-account denial was separately verified at the bank. For this pilot, the first standalone demo is **one authorized discharge read and one unrelated-patient denial, each with a hospital receipt linked to the exact Certa action**.

- Lead with Certa’s registry, ownership, observed actions, policies and stored assessments.
- Build and verify the hospital audit adapter, healthcare reporting and evidence mappings, patient-scope and referral assessments, and Entra workload identity links.
- Show Investigations only if a genuine Finding and its origin and evidence links are verified. A correctly blocked patient-access attempt demonstrates that the hospital boundary worked.

In the recording, spend the most time on the patient-scope decision and its evidence. The hospital screen shows whether the patient received the right follow-up and their information stayed protected. Certa shows who acted, under whose authority, and which records support the conclusion.

## H1–H4 delivery plan

| Phase | Coding work | Acceptance |
| --- | --- | --- |
| **H1 · Synthetic hospital foundation** | Add Docker Compose, FastAPI, HAPI FHIR R4 and PostgreSQL. Seed a two-patient fixture, staff assignment and approved discharge instruction. Add case grants, the discharge-read endpoint and audit receipts. | The assigned read returns approved fields. The unrelated read returns a generic denial. Each operation has its own receipt. |
| **H2 · First agent and both UIs** | Build the Hospital Operations Portal and Patient Services workflow. Register the agent in Certa, add runtime reporting and the separate hospital audit adapter, and implement patient-scope assessment. | Both scenarios run from the portal. In Certa, the exact actions link to the hospital receipts and show the assessment results. |
| **H3 · Complete the three-agent journey** | Add Care Coordination and Scheduling, approved referral checks, transactional booking, retry handling and the relevant Certa assessments. | One valid case produces one follow-up task and one appointment. Invalid prerequisites produce no effect. Booking replays and concurrency preserve one active appointment per referral. |
| **H4 · Azure, Entra and recording acceptance** | Deploy to isolated Azure, enable staff sign-in and workload identities, verify Certa mappings, and rehearse the two-tab flow. | Verify identity attribution, grant revocation, delayed evidence linking, and the policy revision and receipt shown in the recording. |

### First coding steps

1. **`healthpilot1`** Add the local service scaffold and repeatable two-patient fixture.
2. **H1.2** Implement case assignment and grant checks, the discharge-read endpoint, and receipts.
3. **H1.3** Verify both reads end to end and confirm that the denied response contains no patient details.

**Current status** · The design and acceptance criteria are documented. H1 implementation begins after this documentation baseline.
