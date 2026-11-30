"""Run a fresh, loopback-only healthpilot4 acceptance stack."""

import argparse
import atexit
from contextlib import ExitStack, closing, contextmanager
from datetime import datetime, timedelta, timezone
from getpass import getpass
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

import httpx

LAB = Path(__file__).resolve().parents[1]
CERTA_PIN = "498998dffe4ac5066dbe54c07885edc652d16489"
CLICKHOUSE = "clickhouse/clickhouse-server:25.8@sha256:0152dd511befe6a2c2ef53e930726179669b08116da78500b37c51c96ff5ee77"
REDIS = "redis:7.2@sha256:8ee762cfc4d740ebe5f1371b108487a129cf5fd68b40156d183fc17f0ae512dc"


@contextmanager
def container(endpoint, image, port, *options):
    name = f"certa-hp4-{uuid4().hex[:12]}"
    cli = ["docker", "--host", endpoint]
    subprocess.run([*cli, "run", "--rm", "-d", "--name", name, "-p", f"127.0.0.1::{port}",
                    *options, image], stdout=subprocess.DEVNULL, check=True, timeout=240)
    try:
        binding = subprocess.check_output([*cli, "port", name, f"{port}/tcp"], text=True, timeout=10).strip()
        host, published = binding.split(":")
        if host != "127.0.0.1" or not published.isdigit():
            raise RuntimeError("Unexpected disposable container port mapping")
        yield published
    finally:
        subprocess.run([*cli, "rm", "-f", name], stdout=subprocess.DEVNULL, check=False, timeout=30)


@contextmanager
def service(args, cwd, env, stop_signal=signal.SIGTERM, pass_fds=()):
    process = subprocess.Popen(args, cwd=cwd, env=env, start_new_session=True, pass_fds=pass_fds)
    try:
        yield process
    finally:
        if process.poll() is None:
            os.killpg(process.pid, stop_signal)
            try:
                process.wait(timeout=12)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=10)


def wait_http(client, url, label, process=None, seconds=45):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            raise RuntimeError(f"{label} exited before readiness")
        try:
            if client.get(url, timeout=2).status_code == 200:
                return
        except httpx.TransportError:
            pass
        time.sleep(1)
    raise RuntimeError(f"{label} did not become ready")


@contextmanager
def registry_service(repo):
    with closing(socket.socket()) as listener, httpx.Client(trust_env=False) as client:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        fd = listener.fileno()
        env = {**os.environ, "AUTO_DISCOVERY_ENABLED": "false",
               "DATABASE_URL": os.environ["APP_USER_DATABASE_URL"]}
        args = [sys.executable, "-m", "uvicorn", "main:app", "--fd", str(fd), "--no-access-log"]
        with service(args, repo / "apps/registry-service", env, pass_fds=(fd,)) as process:
            wait_http(client, f"{origin}/ready", "Certa registry", process)
            yield origin, process


def scenario(harness, repo, lab_python, portal_port, web_port, password, shared_case=False):
    from jose import jwt
    from passlib.context import CryptContext
    import psycopg2
    from sqlalchemy.engine import make_url

    url, _, org, _, admin, _, reviewer, _, _, _, agent_id, _ = harness.seed()
    os.environ["DATABASE_URL"] = url
    os.environ["BG_WORKER_DATABASE_URL"] = make_url(url).set(
        username="bg_worker", password=os.environ["RLS_BG_WORKER_PASSWORD"],
    ).render_as_string(hide_password=False)
    os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)
    hashed = CryptContext(schemes=["bcrypt"], deprecated="auto").hash(password)
    with psycopg2.connect(url) as con, con.cursor() as cursor:
        cursor.execute("UPDATE users SET preferences = %s::jsonb WHERE id = %s",
                       (json.dumps({"password_hash": hashed}), reviewer))
        cursor.execute("UPDATE agents SET business_owner = %s WHERE id = %s",
                       ("Synthetic clinical operations", agent_id))

    def token(actor):
        return jwt.encode({"sub": actor, "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
                          os.environ["JWT_SECRET"], algorithm="HS256")

    identity = {"agent_ref": "agent-93a", "hospital_ref": "synthetic-hospital",
                "requester_ref": str(uuid4()), "tenant": str(uuid4()), "principal": str(uuid4())}
    patient = str(uuid4())
    fixture_hash = hashlib.sha256((LAB / "healthpilot2/discharge.txt").read_bytes()).hexdigest()
    document = {"encounter_ref": str(uuid4()), "document_ref": str(uuid4()), "version_ref": f"sha256-{fixture_hash}"}
    admin_header = {"Authorization": "Bearer " + token(admin)}
    with ExitStack() as stack:
        registry_origin, registry = stack.enter_context(registry_service(repo))
        os.environ["REGISTRY_SERVICE_URL"] = registry_origin
        client, base = stack.enter_context(harness.gateway())
        def post(path, payload, status=201):
            return harness.expect(client.post(path, headers=admin_header, json=payload), status)

        def source(kind):
            registered = post("healthcare/sources", {"kind": kind, "agent_ref": identity["agent_ref"],
                                                     "hospital_ref": identity["hospital_ref"]})["source_id"]
            key = post("api-keys/", {"name": f"Disposable portal {kind}", "key_type": "healthcare_reporter"}, 200)
            post(f"healthcare/sources/{registered}/keys", {"api_key_id": key["id"]}, 204)
            return registered, key["secret_key"]

        if shared_case:
            from release.verify_executors import bind, register

            referral = str(uuid4())
            actors = register(url, org, identity["tenant"], identity["requester_ref"])
            bind(client, admin_header, actors, {"patient_ref": patient, "referral_ref": referral,
                                               "document": document}, identity["tenant"])
            discharge = actors["discharge"]
            runtime, hospital = discharge["runtime_key"], discharge["hospital_key"]
            identity["agent_ref"] = discharge["identity"]["agent_ref"]
            identity["principal"] = discharge["identity"]["executing_principal_ref"]
        else:
            _, runtime = source("runtime")
            hospital_id, hospital = source("hospital")
            connection = post("enterprise-connections", {
                "provider": "microsoft_entra", "display_name": "Synthetic Entra", "capabilities": ["identity"],
                "external_tenant_or_account_id": identity["tenant"],
            })
            principal = post(f"enterprise-connections/{connection['id']}/identities", {
                "external_identity_id": identity["principal"], "identity_type": "service_principal",
                "display_name": "Synthetic portal executor", "lifecycle_status": "active",
            })
            post(f"agents/{identity['agent_ref']}/enterprise-identities/{principal['id']}/relationships", {}, 201)
            post("healthcare/patient-scope-policies", {
                "schema_version": "healthcare-patient-scope.v2", "hospital_source_id": hospital_id,
                "requester_ref": identity["requester_ref"], "assigned_patient_ref": patient,
                "expected_revision": 0, "approved_document": document,
            })

        agent_refs = [actor["identity"]["agent_ref"] for actor in actors.values()] if shared_case else [identity["agent_ref"]]
        reviewer_header = {"Authorization": "Bearer " + token(reviewer)}
        for agent_ref in agent_refs:
            harness.expect(client.get(f"agents/{agent_ref}", headers=reviewer_header), 200)
        print(f"Verified registry lookup for {len(agent_refs)} synthetic agent(s)", flush=True)

        web_env = {**os.environ, "GATEWAY_URL": base, "REGISTRY_URL": registry_origin,
                   "NEXT_TELEMETRY_DISABLED": "1"}
        web = stack.enter_context(service(["npm", "run", "dev", "--", "-p", str(web_port), "-H", "127.0.0.1"],
                                          repo / "apps/web", web_env))
        web_origin = f"http://127.0.0.1:{web_port}"
        wait_http(client, f"{web_origin}/login", "Certa web app", web, seconds=100)

        portal_env = {key: os.environ[key] for key in ("HOME", "PATH", "DOCKER_HOST", "H1_LAB_ROOT",
                                                       "XDG_RUNTIME_DIR", "TMPDIR") if key in os.environ}
        portal_env.update(H1_DISPOSABLE_STACK="1", HC_CERTA_ENDPOINT=f"{base}/api/v1/ingestion/events",
                          HC_CERTA_WEB_ORIGIN=web_origin, HC_RUNTIME_KEY=runtime, HC_HOSPITAL_KEY=hospital,
                          HC_REVIEWER_TOKEN=token(reviewer), HC_AGENT_REF=identity["agent_ref"],
                          HC_REQUESTER_REF=identity["requester_ref"], HC_EXECUTING_TENANT_REF=identity["tenant"],
                          HC_EXECUTING_PRINCIPAL_REF=identity["principal"], HC_ASSIGNED_PATIENT_REF=patient,
                          HC_DOCUMENT=json.dumps(document))
        portal_args = [str(lab_python), "-m", "healthpilot3.portal", "--certa", "--port", str(portal_port)]
        if shared_case:
            portal_env.update(HC_REFERRAL_REF=referral, HC_WRITE_SOURCES=json.dumps({
                name: {field: actors[name][field] for field in ("identity", "runtime_key", "hospital_key")}
                for name in ("task", "booking")
            }))
            portal_args.append("--scheduling")
        portal = stack.enter_context(service(portal_args, LAB, portal_env, signal.SIGINT))
        portal_origin = f"http://127.0.0.1:{portal_port}"
        wait_http(client, portal_origin, "Hospital portal", portal, seconds=600)

        ready = Path(os.environ["TMPDIR"]) / "healthcare-worker-ready"
        worker_code = """
import sys
import time
from pathlib import Path
from psycopg2 import OperationalError
import main
from app.services.healthcare_linker import link_cycle

ready = Path(sys.argv[1])
failures = 0
while True:
    try:
        link_cycle()
    except OperationalError:
        failures += 1
        print(f"Waiting for the local Certa database ({failures}/6)...", flush=True)
        if failures == 6:
            raise RuntimeError("Local Certa database unavailable to the correlation worker") from None
    else:
        if not ready.exists():
            ready.touch()
        failures = 0
    time.sleep(2)
"""
        worker = stack.enter_context(service([sys.executable, "-c", worker_code, str(ready)],
                                             repo / "apps/correlation-engine", os.environ.copy()))
        deadline = time.monotonic() + 60
        while not ready.exists():
            if worker.poll() is not None:
                raise RuntimeError("Certa correlation worker exited before readiness")
            if time.monotonic() >= deadline:
                raise RuntimeError("Certa correlation worker did not become ready")
            time.sleep(1)
        print(f"Hospital portal: {portal_origin}\nCerta reviewer: {web_origin}/login")
        print(f"Synthetic reviewer email: {reviewer}@example.com", flush=True)
        while all(process.poll() is None for process in (worker, web, portal, registry)):
            time.sleep(2)
        raise RuntimeError("An acceptance process exited. Check the terminal output.")


def run(args):
    if (os.getenv("APP_ENV"), os.getenv("H1_DISPOSABLE_STACK")) != ("test", "1"):
        raise RuntimeError("Run only with APP_ENV=test and H1_DISPOSABLE_STACK=1")
    if len({args.portal_port, args.web_port}) != 2 or not all(
        1024 <= port <= 65535 for port in (args.portal_port, args.web_port)
    ):
        raise ValueError("Use two distinct ports between 1024 and 65535")
    lab_python = args.lab_python.absolute()
    if not lab_python.is_file():
        raise ValueError("Provide the portal virtual environment's Python executable")
    repo = args.certa.resolve(strict=True)
    head = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    if head != CERTA_PIN or subprocess.check_output(["git", "-C", str(repo), "status", "--porcelain",
                                                     "--untracked-files=no"], text=True).strip():
        raise RuntimeError("Use an unchanged checkout of the pinned Certa commit")
    if not (repo / "apps/web/node_modules/.bin/next").is_file():
        raise RuntimeError("Run npm ci in the pinned Certa apps/web directory first")
    dotenv_names = (".env", ".env.local", ".env.development", ".env.development.local", ".env.test", ".env.test.local")
    for directory in (repo, repo / "apps/api-gateway", repo / "apps/correlation-engine", repo / "apps/registry-service", repo / "apps/web"):
        if any((directory / name).exists() for name in dotenv_names):
            raise RuntimeError("Use a disposable Certa checkout without local .env files")
    endpoint = os.getenv("DOCKER_HOST")
    if not endpoint or os.getenv("DOCKER_CONTEXT"):
        endpoint = subprocess.check_output(["docker", "context", "inspect", "--format",
                                            "{{.Endpoints.docker.Host}}"], text=True, timeout=10).strip()
    if endpoint == "unix://":
        endpoint = "unix:///var/run/docker.sock"
    if not endpoint.startswith("unix:///") or not Path(endpoint.removeprefix("unix://")).is_socket():
        raise RuntimeError("A local Docker Unix socket is required")
    keep = {key: os.environ[key] for key in ("HOME", "PATH", "H1_LAB_ROOT", "LANG") if key in os.environ}
    if "H1_LAB_ROOT" not in keep:
        raise RuntimeError("Set H1_LAB_ROOT to the clean pinned enterprise fixture")
    directory = Path(tempfile.mkdtemp(prefix="certa-healthpilot4-", dir="/tmp"))
    atexit.register(shutil.rmtree, directory, ignore_errors=True)
    runtime = directory / "runtime"
    runtime.mkdir(mode=0o700)
    tempfile.tempdir = str(directory)
    os.environ.clear()
    os.environ.update(keep, APP_ENV="test", H1_DISPOSABLE_STACK="1", DOCKER_HOST=endpoint,
                      TMPDIR=str(directory), XDG_RUNTIME_DIR=str(runtime))

    password = getpass("Choose a password for the disposable Certa reviewer: ")
    if not 12 <= len(password.encode()) <= 64:
        raise ValueError("Use a password between 12 and 64 bytes")

    sys.path.insert(0, str(repo / "apps/api-gateway"))
    with ExitStack() as stack, httpx.Client(trust_env=False) as client:
        redis = stack.enter_context(container(endpoint, REDIS, 6379))
        clickhouse = stack.enter_context(container(endpoint, CLICKHOUSE, 8123,
                                                    "-e", "CLICKHOUSE_USER=default",
                                                    "-e", "CLICKHOUSE_PASSWORD=default"))
        os.environ.update(REDIS_HOST="127.0.0.1", REDIS_PORT=redis, REDIS_URL=f"redis://127.0.0.1:{redis}/0",
                          CLICKHOUSE_HOST="127.0.0.1", CLICKHOUSE_PORT=clickhouse,
                          CLICKHOUSE_USER="default", CLICKHOUSE_PASSWORD="default")
        wait_http(client, f"http://127.0.0.1:{clickhouse}/ping", "ClickHouse", seconds=90)
        import verify_healthcare_h1 as harness

        try:
            harness.with_disposable_clickhouse(
                lambda _: scenario(harness, repo, lab_python,
                                   args.portal_port, args.web_port, password, args.shared_case)
            )
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--certa", type=Path, required=True)
    parser.add_argument("--lab-python", type=Path, required=True)
    parser.add_argument("--portal-port", type=int, default=18765)
    parser.add_argument("--web-port", type=int, default=18766)
    parser.add_argument("--shared-case", action="store_true", help="Enable all three separately scoped executors")
    run(parser.parse_args())
