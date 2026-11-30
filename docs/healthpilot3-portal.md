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
