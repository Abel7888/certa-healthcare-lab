# Healthpilot4 · Link portal results to Certa

This slice adds Certa verification to both Patient Services scenarios in the local hospital portal. Use the [Healthpilot3 run guide](healthpilot3-portal.md) to prepare the pinned OpenEMR checkout and Python environment. The standalone command still runs locally with reporting disabled.

## Disposable Certa prerequisites

Use a disposable Certa Gateway with the healthcare schema and correlation worker running, and its local web app. On that stack, use an assigned synthetic patient, agent registration, two agent-bound reporting sources and a published healthcare patient-scope v2 policy. The policy must bind the requester, assigned patient, hospital source and approved document. Follow Certa's existing healthcare H1 verifier for the source bindings, identity mapping and policy fixture. Have a reviewer in the same disposable workspace sign in to the Certa web app.

Provide the following values via the disposable launcher environment. Keep credentials out of source, shell history and test artifacts.

| Variable | Value |
| --- | --- |
| `H1_DISPOSABLE_STACK` | `1` |
| `H1_LAB_ROOT` | Clean pinned enterprise fixture checkout |
| `HC_CERTA_ENDPOINT` | Local Gateway ingestion URL ending in `/api/v1/ingestion/events` |
| `HC_CERTA_WEB_ORIGIN` | Local Certa web app origin |
| `HC_RUNTIME_KEY`, `HC_HOSPITAL_KEY` | Separate source-scoped reporting keys |
| `HC_REVIEWER_TOKEN` | Reviewer bearer token for the same workspace |
| `HC_AGENT_REF` | Registered agent reference |
| `HC_REQUESTER_REF`, `HC_EXECUTING_TENANT_REF`, `HC_EXECUTING_PRINCIPAL_REF` | Synthetic UUID references configured for the case |
| `HC_ASSIGNED_PATIENT_REF` | Synthetic assigned patient UUID |
| `HC_DOCUMENT` | JSON with `encounter_ref`, `document_ref` and `version_ref` matching the approved fixture hash |

The Gateway and web origin require HTTP, literal `127.0.0.1`, and an explicit port. The reporting subprocesses get only their own reporting key on stdin. The hospital subprocess opens the journal through the fixture's read-only collector and selects the exact operation and receipt. This uses the same machine and OS user for all processes.

```bash
.venv/bin/python -m healthpilot3.portal --certa --port 18765
```

## Acceptance

1. Use the portal to run the assigned and unrelated-patient actions. Both cards must retain their Hospital API status and receipt.
2. Use **Check Certa evidence** on each card. The runtime report is published once and its link is checked on subsequent clicks. The portal submits the independent receipt only after reading a linked Action with an unknown assessment and missing hospital evidence. If the correlation worker has yet to link the runtime report, wait for its next cycle and check again.
3. Check again after the receipt is processed. The link opens the exact Certa Action context through the web application's authenticated API route. In Certa, verify the fingerprint, observation and operation, hospital receipt, requester, executor, and owner. Confirm the earlier unknown assessment is intact and a separate satisfied assessment has been appended. The unrelated request should have a verified denial and zero upstream calls. Evidence checks reuse the saved operation and never repeat the hospital read.

This is the two-scenario local integration. Coordination and scheduling portal controls, hosted Entra validation and hosted evidence collection have separate acceptance.
