# Healthpilot3 · Hospital Operations Portal

The local portal opens one fictional discharge follow-up case. Run the approved read and the unrelated-patient scenario from the same worklist. The Patient Services workflow invokes the existing Hospital API for each action. A separate journal read verifies the receipt before the portal displays the outcome. Each action has its own operation and receipt IDs.

## Run locally

Use the healthcare lab's portal branch, Python 3.11, a local Docker Unix socket and a separate, unchanged enterprise lab checkout at `83fdbf78ff00926bdb52c9c852db5cc369b4d689`. The enterprise lab is private. Authenticate Git with an account that can read it, then run from the healthcare lab root. If you already have the clean pinned checkout, set `H1_LAB_ROOT` to it and skip the three Git commands.

```bash
export H1_LAB_ROOT="$HOME/certa-enterprise-healthpilot3"
git init "$H1_LAB_ROOT"
git -C "$H1_LAB_ROOT" fetch --depth 1 https://github.com/Abel7888/certa-enterprise-lab.git \
  83fdbf78ff00926bdb52c9c852db5cc369b4d689
git -C "$H1_LAB_ROOT" checkout --detach FETCH_HEAD

python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r "$H1_LAB_ROOT/healthcare/requirements.txt"
python -m healthpilot3.portal
```

From Windows, run the commands in Ubuntu-Certa with Docker Desktop running. Use `"$HOME/.local/bin/python3.11"` if the uv-managed Python is outside your PATH. Use a fresh virtual environment for the standalone portal so the pinned enterprise fixture namespace resolves as expected.

On a cold start, the portal allows up to five minutes for the OpenEMR database to initialize. A timeout prints the disposable project's container status and the last database error code before cleanup.

Open `http://127.0.0.1:8765` after the terminal prints the portal address. Use the printed loopback IP. The approved read should display HTTP 200, the synthetic follow-up text and a confirmed upstream read. The unrelated request should display HTTP 403 and “No request sent,” without discharge text in its result. Both should display distinct hospital receipts.

Press Ctrl+C in the terminal to stop the portal and tear down its disposable OpenEMR project. This slice uses the existing local hospital journal. Certa action links are the next integration acceptance check in `healthpilot4`.

## Live local browser acceptance

The operator ran the standalone portal on Windows via Ubuntu-Certa and Docker Desktop at executable commit `530649323e62657d9e54e4ce55a57892077b66df`. After WSL localhost connectivity was restored, the portal ran on loopback port `18765`. Both results below were captured from the browser using the real disposable OpenEMR fixture and synthetic data.

| Scenario | Hospital API | OpenEMR | Operation ID | Hospital receipt |
| --- | --- | --- | --- | --- |
| Assigned patient | HTTP 200, approved synthetic follow-up text shown | HTTP 200 | `019de30d-5b8c-495b-b8d9-a66276ac4ac1` | `6bc24abd-6fba-4240-96af-90b04e391a04` |
| Unrelated patient | HTTP 403, discharge text withheld | No request sent | `47768d01-4b8e-45c3-ad25-33d9a0cebc23` | `6dd5c9e9-e33c-4cbc-8c20-95813dc3134a` |

The live local Patient Services browser check passed. Portal-to-Certa reporting and exact Action links remain Healthpilot4 acceptance items.

## Local Care Coordination slice

Install the pinned hospital database requirements into the standalone portal venv and start the portal with `--coordination`.

```bash
.venv/bin/python -m pip install -r healthpilot5/requirements.txt
.venv/bin/python -m healthpilot3.portal --coordination --port 18765
```

The portal seeds one active referral bound to the same synthetic patient and approved discharge attachment. Before the discharge read, a task submission must return HTTP 403. After the approved read, select **Create follow-up task**. Verify one committed task, operation ID and hospital receipt. Repeating the same submission uses the original operation ID and the Hospital API's existing replay handling. The ephemeral PostgreSQL store is stopped during portal cleanup.

The task control dispatches a separate Care Coordination subprocess with its own Hospital API bearer. The portal confirms the response against the hospital receipt before rendering the committed task.

## Local shared-case Scheduling slice

Use the same hospital PostgreSQL requirements as Care Coordination. Start the portal with `--scheduling` to enable both task and booking controls.

```bash
.venv/bin/python -m healthpilot3.portal --scheduling --port 18765
```

Read the approved discharge instructions, create the task, then select **Book follow-up**. The portal uses the same patient, referral and committed task for the eligible synthetic slot. Verify HTTP 201, the appointment and a hospital receipt. Select **Retry booking** to verify HTTP 200, the original appointment, a new attempt receipt and one active booking. The booking control stays unavailable until the task has a verified receipt.

The portal HTTP check passed using the real Hospital APIs and PostgreSQL on loopback, the Patient Services graph, and simulated OpenEMR responses. PostgreSQL retained one task, one booking and one slot reservation. The test used a TCP test adapter for embedded PostgreSQL because the executor blocks Unix sockets. Live OpenEMR, browser and Certa acceptance of the complete shared-case portal remain pending. Task creation and booking run in separate subprocesses with distinct synthetic executor identities and route-scoped Hospital API bearers. An independently invoked collector reads write receipts with a database role that cannot write. The disposable Certa launcher’s `--shared-case` option uses the existing three-actor verifier setup to create separate runtime and hospital sources for each executor.
