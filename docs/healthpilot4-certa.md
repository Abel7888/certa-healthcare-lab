# Healthpilot4 · Link portal results to Certa

This slice adds Certa verification to both Patient Services scenarios in the local hospital portal. Use the [Healthpilot3 run guide](healthpilot3-portal.md) to prepare the pinned OpenEMR checkout and Python environment. The standalone command still runs locally with reporting disabled.

## Run both local UIs

The acceptance launcher starts fresh disposable Redis, ClickHouse, Certa Gateway, registry service, correlation worker, the local Certa web app, and the hospital portal against OpenEMR. Certa's existing verifier seeds an isolated embedded PostgreSQL database. Run as a regular Linux or WSL user with Docker Desktop running, Git access to the private Certa repository, Python 3.11, and Node.js/npm suitable for Certa's web checkout.

From the healthcare lab branch, assuming the existing portal virtual environment and pinned OpenEMR checkout from [healthpilot3](healthpilot3-portal.md), run:

```bash
(
  set -e
  export GIT_TERMINAL_PROMPT=0
  export H1_LAB_ROOT="$HOME/certa-enterprise-healthpilot3"
  certa_root="$HOME/certa-hp4-acceptance"
  python311="$HOME/.local/bin/python3.11"

  docker info --format '{{.ServerVersion}}'
  git init -q "$certa_root"
  git -C "$certa_root" fetch --depth 1 https://github.com/Abel7888/certa.git \
    498998dffe4ac5066dbe54c07885edc652d16489
  git -C "$certa_root" checkout --detach FETCH_HEAD

  git fetch origin main
  requirements=$(mktemp)
  trap 'rm -f -- "$requirements"' EXIT
  git show FETCH_HEAD:release/certa-disposable.txt > "$requirements"
  "$python311" -m venv "$certa_root/.venv"
  "$certa_root/.venv/bin/python" -m pip install -r "$requirements"
  (cd "$certa_root/apps/web" && npm ci)

  APP_ENV=test H1_DISPOSABLE_STACK=1 "$certa_root/.venv/bin/python" -u \
    -m healthpilot4.acceptance --certa "$certa_root" --lab-python .venv/bin/python
)
```

The launcher prompts for a new disposable reviewer password without echoing it. After readiness it prints the synthetic reviewer email and both URLs. Sign in using the password you chose and complete the checks below in the hospital portal and Certa tabs. Press Ctrl+C in the terminal when finished. Ports default to `18765` for the portal and `18766` for Certa. Stop any earlier portal run before starting this one.

## Use an existing disposable Certa stack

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
3. Check again after the receipt is processed. The link opens a Certa reviewer page for the exact Action. The page uses the signed-in reviewer session to fetch the existing tenant-scoped evidence endpoint. In Certa, verify the fingerprint, observation and operation, hospital receipt, requester, executor, and owner. Confirm the earlier unknown assessment is intact and a separate satisfied assessment has been appended. The unrelated request should have a verified denial and zero upstream calls. Evidence checks reuse the saved operation and never repeat the hospital read.

This is the two-scenario local integration. Coordination and scheduling portal controls, hosted Entra validation and hosted evidence collection have separate acceptance.

The disposable launcher verifies registry lookups for the three registered agents before starting the web app. In the walkthrough, open each linked Action and confirm both assessments and the hospital receipt after a full browser reload. The case timeline links to the original booking and the replay receipt separately.
