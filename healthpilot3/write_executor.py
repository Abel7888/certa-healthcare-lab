"""Scoped subprocess for one portal task or booking attempt."""

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

import httpx

from healthpilot4.reporting import loopback_origin

WRITES = {
    "task": ("/v1/care-coordination/tasks", "care_coordination_task_create", 3, {201}),
    "booking": ("/v1/follow-up-bookings", "follow_up_appointment_book", 4, {200, 201}),
}


def dispatch(stage, *, endpoint, token, identity, request):
    result = subprocess.run(
        [sys.executable, "-m", "healthpilot3.write_executor", stage],
        input=json.dumps({"endpoint": endpoint, "token": token, "identity": identity, "request": request}),
        capture_output=True, text=True, check=True, timeout=60,
        env={name: os.environ[name] for name in ("PATH",) if name in os.environ},
    )
    return json.loads(result.stdout)


def execute(stage, config):
    path, action, version, accepted = WRITES[stage]
    endpoint = config["endpoint"]
    if not endpoint.endswith(path):
        raise ValueError("Executor received a different Hospital API route")
    loopback_origin(endpoint.removesuffix(path))
    request = config["request"]
    response = httpx.post(endpoint, json=request, timeout=45, trust_env=False,
                          headers={"Authorization": f"Bearer {config['token']}"})
    body = response.json()
    if response.status_code not in accepted:
        return {"status": response.status_code}
    refs = {"reported_task_ref": body["task"]["task_ref"]} if stage == "task" else {
        "reported_appointment_id": body["booking"]["appointment_id"], "attempt_kind": "create",
    }
    identity = config["identity"]
    event = uuid5(NAMESPACE_URL, f"certa:portal:{identity['agent_ref']}:{request['operation_id']}")
    observation = {
        **identity, **request, **refs, "action": action, "schema_version": f"healthcare-runtime.v{version}",
        "source_event_id": str(event), "reported_outcome": "allowed",
        "observed_at": datetime.now(timezone.utc).isoformat(),
    }
    return {"status": response.status_code, "body": body, "observation": observation}


if __name__ == "__main__":
    print(json.dumps(execute(sys.argv[1], json.load(sys.stdin))))
