#!/usr/bin/env bash
set -euo pipefail

lab_sha=83fdbf78ff00926bdb52c9c852db5cc369b4d689
certa_sha=f9b4145c569dc42813f5f3a638d79f0cd2050dfc
python_bin="${HEALTHPILOT_PYTHON:-python3.11}"

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

for command in git docker "$python_bin"; do
    command -v "$command" >/dev/null 2>&1 || fail "Missing prerequisite: $command"
done

"$python_bin" -c 'import sys; raise SystemExit(sys.version_info[:2] != (3, 11))' ||
    fail 'The pinned rehearsal requires Python 3.11.'

# Use the same Docker endpoint for preflight and the upstream rehearsal.
if [[ -n "${DOCKER_CONTEXT:-}" || -z "${DOCKER_HOST:-}" ]]; then
    docker_endpoint="$(docker context inspect --format '{{.Endpoints.docker.Host}}')" ||
        fail 'Could not determine the Docker endpoint.'
else
    docker_endpoint="$DOCKER_HOST"
fi
case "$docker_endpoint" in
    unix://) docker_endpoint=unix:///var/run/docker.sock ;;
    unix:///*) ;;
    *) fail 'Use a local Docker Unix socket for this rehearsal.' ;;
esac
[[ -S "${docker_endpoint#unix://}" ]] || fail 'Start Docker on the selected local Unix socket.'
unset DOCKER_CONTEXT
export DOCKER_HOST="$docker_endpoint"
docker compose version >/dev/null || fail 'Docker Compose v2 is required.'
docker info >/dev/null || fail 'The local Docker daemon is unavailable.'

work_dir="$(mktemp -d)"
trap 'rm -rf -- "$work_dir"' EXIT

checkout_revision() {
    local repo="$1" revision="$2" destination="$3"
    git init -q "$destination"
    git -C "$destination" fetch --quiet --depth 1 "https://github.com/Abel7888/$repo.git" "$revision"
    git -C "$destination" checkout --quiet --detach FETCH_HEAD
    [[ "$(git -C "$destination" rev-parse HEAD)" == "$revision" ]] ||
        fail "Unexpected revision for $repo"
}

checkout_revision certa-enterprise-lab "$lab_sha" "$work_dir/lab"
checkout_revision certa "$certa_sha" "$work_dir/certa"
"$python_bin" -m venv "$work_dir/venv"
rehearsal_python="$work_dir/venv/bin/python"
"$rehearsal_python" -m pip install \
    -r "$work_dir/lab/healthcare/requirements.txt" \
    "$work_dir/certa/packages/shared-schemas" \
    "$work_dir/certa/packages/sdk-python"

# The SDK imports a top-level healthcare schema module. Give the temporary
# fixture a distinct package name so both imports resolve in the child process.
fixture_package="$work_dir/lab/certa_openemr_rehearsal"
mv "$work_dir/lab/healthcare" "$fixture_package"
touch "$fixture_package/__init__.py"
"$rehearsal_python" - "$fixture_package/rehearse.py" <<'PYTHON'
from pathlib import Path
import sys

path = Path(sys.argv[1])
source = path.read_text(encoding="utf-8")
source = source.replace("from healthcare.hospital import ", "from .hospital import ")
source = source.replace("from healthcare.openemr import ", "from .openemr import ")
source = source.replace('"healthcare.rehearse"', '"certa_openemr_rehearsal.rehearse"')
path.write_text(source, encoding="utf-8")
PYTHON

cd "$work_dir/lab"
"$rehearsal_python" -m certa_openemr_rehearsal.rehearse
