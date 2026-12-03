# Certa Healthcare Lab

A synthetic hospital pilot for reviewing how AI agents access patient records, carry out approved work, and leave evidence that hospital staff and governance reviewers can verify.

[Healthpilot2 handoff](HANDOFF.md) covers the disposable OpenEMR discharge read, the Certa evidence chain and the exact source pins.

## What the healthcare pilot should prove

**A hospital can let three agents help with discharge follow-up while keeping control over which patient they can access, what they can do, and how their actions are reviewed.** Follow one fictional patient from discharge instructions to a booked appointment. Then switch from the Hospital Operations Portal to the separate Certa healthcare workspace and reconstruct the same case.

| What the audience wants to know | Hospital Operations Portal | Certa |
| --- | --- | --- |
| **Did the agent access the right patient’s record?** | Patient Services retrieves only approved discharge information for the assigned patient. An unrelated-patient request is denied without exposing record details. | Open both actions and show the staff requester, executing identity, accountable owner, patient-scope policy and matching hospital decisions. |
| **Did the agent carry out an approved instruction?** | Care Coordination creates a follow-up task from an existing approved referral and shows the source instruction. | Trace the action to the approved instruction version, referral and receipt confirming task creation. |
| **Can staff trust the booking outcome?** | Scheduling books an eligible appointment. A repeat request leaves one active booking. | Match the booking action to its receipt. Use a hospital reconciliation record to verify that one active booking exists for the referral. |
| **Can a reviewer tell when evidence is incomplete?** | The hospital retains a receipt while delivery to Certa is delayed in a rehearsed scenario. | Show the pending evidence, then reopen the action once its receipt is linked. Show when the assessment became verifiable. |

## Architecture

The Hospital Operations Portal and Certa are separate signed-in UIs. Staff sign in to the portal through Microsoft Entra ID. A workflow runner dispatches Patient Services, Care Coordination and Scheduling as bounded Python/LangGraph workflows with distinct workload identities. The FastAPI Hospital API validates case grants and enforces access, referral and booking rules during each call. OpenEMR serves synthetic clinical records through its FHIR API and uses MariaDB. The lab’s separate PostgreSQL database stores workflow state, bookings, audit receipts and the delivery outbox. Build locally with Docker Compose before deploying to an isolated Azure environment.

Agent runtimes report what they attempted and observed. A separately credentialed hospital audit adapter submits hospital-side evidence. Certa matches these records using the shared case reference and operation ID, verifies attribution and evaluates the enrolled evidence retrospectively. The [full architecture](docs/pilot-architecture.md) describes identity, data contracts, retries, deployment and acceptance.

## What Certa is ready to build on

In the Northstar Customer Support walkthrough, two authorized reads had stored retrospective assessments. The unrelated-account denial was separately verified at the bank. The H1 rehearsal uses an OpenEMR FHIR `Patient` resource to verify the allowed and denied cases and their exact Certa links. The first standalone pilot demo still requires **one authorized discharge read and one unrelated-patient denial, each with a hospital receipt linked to the exact Certa action**. See the [clinical store decision and H1 fixture pin](docs/pilot-architecture.md#1-architecture-decision).

- Lead with Certa’s registry, ownership, observed actions, policies and stored assessments.
- Build and verify the hospital audit adapter, healthcare reporting and evidence mappings, patient-scope and referral assessments, and Entra workload identity links.
- Show Investigations only if a genuine Finding and its origin and evidence links are verified. A correctly blocked patient-access attempt demonstrates that the hospital boundary worked.

In the recording, spend the most time on the patient-scope decision and its evidence. The hospital screen shows whether the patient received the right follow-up and their information stayed protected. Certa shows who acted, under whose authority, and which records support the conclusion.

## Technical work plan

The [technical work plan](docs/technical-work-plan.md) defines `healthpilot1` through `healthpilot8`, with acceptance checks and the Certa platform handoff.

Start with [`healthpilot 1.0`](docs/technical-work-plan.md#healthpilot-10--openemr-baseline) to pin the OpenEMR baseline for the local hospital and repeatable two-patient fixture. The first two-UI acceptance gate is `healthpilot4`, when each patient-read action can be matched to its hospital receipt in Certa.

## Capability checkpoint and pilot lessons

[Healthcare capabilities and lessons](docs/healthcare-capabilities-and-lessons.md) records the reusable Certa additions, disposable verification, source ownership and remaining merge/hosted gates. Keep Certa H1–H4 separate from lab healthpilot numbering. Append connected-pilot lessons only after testing, with exact release and evidence references; do not treat rehearsal success as hosted acceptance.
