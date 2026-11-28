# Resume — approved discharge milestone and next H2 slice

Checkpoint: November 27, 2026 (America/New_York).
Purpose: retain completed disposable work and tomorrow's Devin prompt. Documentation only; no implementation or operational action authorized by this note.

## Completed checkpoint

The owner reported the approved discharge milestone passed on the disposable OpenEMR–Certa stack. PR descriptions and the pinned healthcare handoff corroborate the scope; this note's author did not independently rerun tests, inspect the supplied attachment bytes or watch the video.

- Assigned-patient access retrieves approved discharge information from authenticated OpenEMR resources.
- Unrelated-patient access is denied before an upstream OpenEMR request.
- The Hospital API checks patient, encounter, document and approved content version and returns only allowlisted fields.
- Runtime reports and independently collected hospital journal evidence remain separate.
- Exact observation/Action IDs and fingerprints, pinned policy revisions and original unknown-to-later assessment history survived the populated reviewer browser reload.
- Missing, unapproved and mismatched document versions were exercised; actual retrieved content hashes remain source evidence rather than invented versions.
- Reported validation passed: joint verifier, populated reviewer walkthrough, all six required security suites, focused F2.2/F2.3 regressions and Web type checking.
- Devin Review reports all findings resolved on core PR87 and nothing to fix on healthcare PR3. Both remain open/unmerged; review status does not establish hosted acceptance.

## Exact tested sources and dependencies

| Component | Tested revision / review |
| --- | --- |
| Certa discharge | [9b6884e0b9e9ae5353914fa0a4a7aa91a102a14f](https://github.com/Abel7888/certa/commit/9b6884e0b9e9ae5353914fa0a4a7aa91a102a14f), [PR87](https://github.com/Abel7888/certa/pull/87) |
| Healthcare discharge lab | [5c1befeb2be6eba38992d4e674f32131aff5f291](https://github.com/Abel7888/certa-healthcare-lab/commit/5c1befeb2be6eba38992d4e674f32131aff5f291), [PR3](https://github.com/Abel7888/certa-healthcare-lab/pull/3) |
| Reused enterprise H1 fixture | [83fdbf78ff00926bdb52c9c852db5cc369b4d689](https://github.com/Abel7888/certa-enterprise-lab/tree/83fdbf78ff00926bdb52c9c852db5cc369b4d689/healthcare), [PR48](https://github.com/Abel7888/certa-enterprise-lab/pull/48) |
| Certa H1 parent | [f9b4145c569dc42813f5f3a638d79f0cd2050dfc](https://github.com/Abel7888/certa/commit/f9b4145c569dc42813f5f3a638d79f0cd2050dfc), [PR86](https://github.com/Abel7888/certa/pull/86) |
| Healthcare architecture parent | [1eee472f95cfc2bac538c1d74c9121b9dc4456f3](https://github.com/Abel7888/certa-healthcare-lab/commit/1eee472f95cfc2bac538c1d74c9121b9dc4456f3), [PR1](https://github.com/Abel7888/certa-healthcare-lab/pull/1) |

Core PR87 is stacked on PR86's branch; healthcare PR3 is stacked on PR1's branch. Preserve dependency order and tested pins. Do not treat either child as merged into main or retarget/merge without separate review.
[Exact discharge handoff](https://github.com/Abel7888/certa-healthcare-lab/blob/5c1befeb2be6eba38992d4e674f32131aff5f291/HANDOFF.md) retains image digests, source representation and rehearsal commands. These commands are historical documentation, not instructions to rerun completed work.

## Representation and evidence limits

OpenEMR7.0.3 and MariaDB10.11 are the selected disposable backend. DocumentReference reports a fixed FHIR meta.versionId of1. The approval therefore pins the SHA-256 of the actual retrieved Binary attachment bytes, with the patient/encounter/document references. A content hash identifies bytes; it is not an independently authenticated approval or a complete native clinical version history.

The fixture used native chart upload/tagging and a read-only disposable SQL lookup for setup after the tested standard document POST returned404. Runtime retrieval uses authenticated FHIR resources. Do not describe setup as a universally supported REST document-create integration or replace this with direct production SQL writes.

The generic Activity status remains “Unavailable”; the expanded healthcare panel shows the recorded outcomes. This is a known UI limitation, not evidence of missing healthcare assessment results. Broader Activity correction remains separate work.

Hosted Entra discovery/token compatibility, independently operated hosted evidence collection, and the Hospital Operations Portal remain pending. Local bearer fixtures and reviewed Entra mappings are not live Entra token acceptance. Hospital access rules are enforced during the call; Certa's assessment remains retrospective.

The user listed discharge-test-evidence.json, verifier.log and browser-api-after-reload.json. Their private bytes were not inspected or copied in this documentation task. Preserve original artifacts privately; no credentials, clinical text, presigned attachment URLs or raw journals belong here.

## Next milestone

**Certa H2 — approved instruction/referral to follow-up task.** Lab counterpart: the bounded Care Coordination work described under healthpilot5; do not rename product H2 to healthpilot2, which already identifies the completed discharge read.

H2 should produce a real persisted synthetic coordination task, related to an existing approved instruction and active referral, and an independent hospital receipt. It must not invent a new clinical referral or change the treatment plan. The task may live in the integration's explicitly identified workflow store; do not label it an OpenEMR-native task unless that native integration is actually verified.

The portal's earlier healthpilot3/4 gates remain open; a disposable H2 API/browser rehearsal does not close those lab gates. Booking remains H3, hosted work remains separately authorized H4 work.

## Tomorrow's Devin prompt

Continue with **Certa H2: approved instruction/referral to Care Coordination task**. Read current repository instructions and the pinned PR87/healthcarePR3 handoffs before editing. Verify current branch heads and preserve the reviewed dependency chain; no merges are authorized.

Repositories:
- Abel7888/certa: reusable versioned contracts, policy assessment, SDK/API support and reviewer detail.
- Abel7888/certa-healthcare-lab: synthetic referral/task fixtures, Hospital API, bounded LangGraph coordination flow and independent receipts.
- Reuse the exact enterprise H1 fixture pin; do not alter the finance pilot or original evidence.

Build one bounded slice:
1. Create one controlled active referral fixture tied to the same synthetic patient and encounter. Bind it to the approved instruction's exact document reference and attachment-content hash.
2. Create one persisted follow-up task only when patient, assignment, referral and approved instruction bindings are valid. Preserve a stable logical request identity and reject conflicting reuse; replay must not create a second task.
3. Collect the hospital task receipt separately from the runtime observation. Retain task ID, case/operation references, referral and instruction/version bindings, outcome and timestamps without clinical text.
4. Add the minimum additive Certa contract, assessment and reviewer changes. Missing or mismatched proof cannot satisfy provenance. Preserve earlier assessment snapshots and exact action/fingerprint linkage.
5. Show the matching task/action/evidence/assessment in a populated disposable reviewer walkthrough and short video.

Verify valid creation; wrong patient; inactive/missing referral; changed/unapproved instruction bytes; identical replay and conflicting reuse; and delayed evidence. Denials leave no task. Clearly distinguish hospital denial from a genuine policy violation; do not manufacture Findings.

Run focused tests and repository-required security checks. Reuse unchanged evidence; repeat broader suites only for changed behavior, failures or required gates. Preserve H1 clients and finance behavior.

Return bounded review PRs, tested pins, evidence and updated handoffs with separate API/runtime, browser and hosted verdicts. Keep Hospital Operations Portal delivery, booking, broad Activity redesign, hosted Entra work, paid resources, credentials, grants, deployments and historical evidence changes outside this slice.
