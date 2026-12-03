# Healthcare capabilities and pilot lessons

Checkpoint: November 28, 2026 (America/New_York).
Status: reusable product changes and disposable verification recorded; ordered merge and hosted acceptance remain separate gates.

## Purpose and naming

Retain the healthcare capabilities added to Certa, their acceptance boundaries and future customer reuse. Append lessons from the connected hospital pilot after the tests actually occur.

- **Certa H1–H4:** product healthcare contracts, assessments, reviewer support and release/integration acceptance.
- **healthpilot1–8:** dedicated lab environment, Hospital Operations Portal and scenario work. Lab healthpilot3 is not Certa H3.
- **Core Phases1–12:** unchanged product roadmap. These rehearsals do not complete proposed discovery, investigation or enforcement phases.

## Capabilities added

| Capability | Reusable Certa implementation | Hospital/lab responsibility and verified boundary |
| --- | --- | --- |
| Patient-scope review | H1 versioned observations, separately scoped runtime/hospital sources, exact Action links, patient-scope assessments and identity/owner context | Hospital authorizes access. Disposable assigned read and unrelated denial were verified; correctly enforced denial does not automatically create a Finding. |
| Approved discharge information | Versioned document/encounter bindings and approval assessment in Certa PR87 | OpenEMR7.0.3 document projection reports fixed FHIR version1; the hospital approval pins the actual attachment SHA-256. This identifies content, not a complete native clinical revision history. |
| Coordination task provenance | H2 task/referral/instruction contracts and assessment detail | Hospital PostgreSQL is the authoritative task store. Task and receipt commit atomically; invalid prerequisites create no task. Do not label this an OpenEMR-native task. |
| Booking and reconciliation | H3 attempt, appointment, prerequisite and booking-count evidence; exact per-attempt Actions and assessment history | Hospital PostgreSQL enforces referral/slot uniqueness and commits booking, reservation, receipt and outbox atomically. Replay/concurrency/timeout behavior was exercised on disposable fixtures. |
| Evidence progression | Original unknown snapshot retained; a later source-supported assessment is appended, preserving IDs and fingerprints | Runtime observations and hospital receipts are separate. Delivery, evidence eligibility, business outcome and assessment are distinct facts. |
| Three-executor accountability | Existing Certa registrations, scoped source bindings, reviewed identity relationships and owner snapshots reused | H4.1 used three separate runtime processes and a separate local collector. Distinct credentials, role/case denials and exact per-agent evidence were verified; shared machine/OS-user isolation is not hosted isolation. |
| Activity and login correction | Certa PR90 separates runtime/hospital badges and counts and safely renders login-validation errors | Disposable API/browser and regression results reported passing. Production HTTPS/session behavior and deployed availability are unverified. |

Code ownership:
- [Certa](https://github.com/Abel7888/certa): reusable schemas, SDK/API, migrations, correlation, assessments, identity context and reviewer UI.
- [Healthcare lab](https://github.com/Abel7888/certa-healthcare-lab): OpenEMR setup, synthetic data, agents, Hospital API, workflow state, portal and hospital collector.
- [Enterprise fixture](https://github.com/Abel7888/certa-enterprise-lab/pull/48): preserved exact-pinned H1 test dependency, not a reason to mix finance and healthcare deployments.

## Verification and source custody

Acceptance is attributed to the retained Devin/owner checkpoints and PR handoffs, not freshly rerun by this documentation session.

| Milestone | Source / exact input | Recorded verification |
| --- | --- | --- |
| H1 | [Certa86](https://github.com/Abel7888/certa/pull/86), [enterprise48](https://github.com/Abel7888/certa-enterprise-lab/pull/48) | Patient allow/deny, separate evidence, assessment history and populated reviewer. |
| Approved discharge | [Certa87](https://github.com/Abel7888/certa/pull/87), [healthcare3](https://github.com/Abel7888/certa-healthcare-lab/pull/3) | Approved attachment retrieval and version/hash mismatch cases. |
| H2 | [Certa88](https://github.com/Abel7888/certa/pull/88), [healthcare5](https://github.com/Abel7888/certa-healthcare-lab/pull/5) | Task commitment, five denial cases, replay/conflict, outage/rollback and reviewer/API agreement. |
| H3 | [Certa89](https://github.com/Abel7888/certa/pull/89), [healthcare6](https://github.com/Abel7888/certa-healthcare-lab/pull/6) | Sixteen attempts, concurrency, uniqueness, lost-response reconciliation and preserved caller-unknown outcomes. |
| H4.0 | [healthcare7](https://github.com/Abel7888/certa-healthcare-lab/pull/7) | One complete case; three Actions and six assessments. Used one synthetic executor, not proof of three executors. |
| H4.1 | [healthcare9](https://github.com/Abel7888/certa-healthcare-lab/pull/9) | Forty focused checks and populated non-admin reviewer reload for three distinct executors; security-suite passes reported. |
| Final UI/login candidate | [Certa90](https://github.com/Abel7888/certa/pull/90), executable `cc377782c4694ce02b0a000e5fcf7c931c790049` | Focused Activity API/browser, H1/H4.1, affected finance/legacy Activity, six security suites and Web type-check passes reported. |

Preserve earlier executable pins:
- Certa H3: `191b242a553e0acee91bd5e4530ed0e06b398a42`.
- Enterprise fixture: `83fdbf78ff00926bdb52c9c852db5cc369b4d689`.
- H4.1 executable: `a9c364e8dfb80bc8d881aac3071c5c6cae8259a9`; documentation successor `9cfe8d22044ec01cf4c0dde047c2b54d79bd15b8`.
- [Release manifest](https://github.com/Abel7888/certa-healthcare-lab/blob/e0003a2e32fa5c95349b29378391dd2f7c8a3004/docs/h4-0-release.md) and [H4.1 checkpoint](https://github.com/Abel7888/certa-healthcare-lab/blob/9cfe8d22044ec01cf4c0dde047c2b54d79bd15b8/docs/h4-1-three-executors.md) retain component pins, image/package inputs and limitations.

At this note's repository check, Certa90 and healthcare9 remain open/unmerged. The merge instruction is not a merge receipt. After the ordered merge, append actual merge SHAs, final main heads and any changed verification here; do not infer deployment from merge. Check external merge-triggered deployments before landing changes.

## Current hospital pilot checkpoint

Owner-supplied context: healthpilot3 has a local portal with approved-discharge read and unrelated-patient denial. Chromium checks used the real Patient Services workflow, Hospital API and journal with simulated OpenEMR responses. The portal's real OpenEMR browser run remains pending in that checkpoint. Exact portal-to-Certa integration is healthpilot4.

That portal result is separate from the real disposable OpenEMR component rehearsals above. Read the latest portal PR/handoff before resuming; do not describe either as hosted portal acceptance.

## Engineering lessons already supported by rehearsals

1. Job completion, runtime outcome, hospital outcome, delivery and assessment need separate fields and counters.
2. A timeout is not proof of rollback. Preserve caller-unknown and reconcile the original operation against committed hospital state.
3. Evidence arrival must append assessment history, not rewrite the original unknown result.
4. A reported FHIR version may not distinguish content on the selected release; verify actual bytes and approval binding.
5. Three workflow steps are not three agents. Executor separation needs distinct identities, sources, permissions and verified handoffs.
6. A synthetic manually reviewed principal is not live Entra discovery or token validation.
7. Runtime-process separation and local collector credentials are useful tests, not proof of independently operated hosted custody.
8. Negative outcomes can be correct. Hospital denial is not automatically a Certa violation or Finding.

These are findings from bounded synthetic engineering tests, not clinical validation, model-safety results or compliance certification.

## Remaining gates

- Ordered merge with reviewed ancestry, preserved tested SHAs and final release record.
- Actual portal integration and exact Certa deep links.
- Azure/private-network and persistent service configuration where selected.
- Real Entra staff/workload tokens, role isolation and identity provenance.
- Independently operated hospital collector with durable checkpoint/restart behavior.
- Backup/restore and authoritative state/evidence reconciliation across required stores.
- Hosted least-privilege reviewer and HTTPS session acceptance.

The rehearsals are deterministic with zero model calls. Model behavior and prompt-injection testing require separate explicitly identified model-invoking cases. Certa retrospective assessment is not inline authorization/PEP enforcement. Native case graphs, full financial/healthcare export and unverified investigation/response capabilities must not be implied.

## Lessons from connected pilot testing — to append after execution

No connected/hosted pilot lessons are recorded yet. Do not prefill expected successes as observations.

For each future entry, record:
- Test date, environment, actual source/image/schema revisions and test owner.
- Expected behavior versus actual hospital state and Certa records.
- Case, operation, Action/fingerprint, receipt and assessment references.
- Evidence limitations and sanitized/private artifact location.
- Classification: product defect, integration issue, operator tooling, validation gap or enhancement.
- Reusable Certa change versus lab-specific change, with issue/PR, owner and acceptance check.
- Resolution and re-verification result, retaining the original failed/unknown evidence.

Keep clinical content, credentials, raw private journals and expiring signed URLs out of Git. Productization follows reviewed contract → tests → release → deployment verification → customer integration acceptance.

## Documentation change boundary

This checkpoint adds documentation only. It does not authorize or perform merges, deployment, migrations, credentials, grants, new workloads or historical evidence changes. Read it alongside the latest release, portal and hosted-readiness handoffs.
