# H4.0 healthcare release candidate

The release candidate combines the H1 patient scope and discharge contracts, H2 coordination task and H3 booking. The dedicated healthcare lab owns the synthetic rehearsal. OpenEMR and the Hospital API enforce access, the hospital sources record decisions, and Certa links and assesses the evidence after execution. See the [hosted readiness and cutover proposal](h4-0-hosted-readiness.md).

## Dependency and merge order

All nine source PRs were open and mergeable with Devin Review passing when checked for H4.0. The review column records that automated check. Merge, hosted deployment and acceptance each need their own evidence. Acceptance below describes the scope of the prior disposable or design result.

| PR and branch | Executable or design pin | Reviewed head | Merged | Deployed for healthcare | Accepted scope |
| --- | --- | --- | --- | --- | --- |
| [Enterprise fixture #48](https://github.com/Abel7888/certa-enterprise-lab/pull/48) · `devin/1795836747-healthcare-h1-openemr` | `83fdbf78ff00926bdb52c9c852db5cc369b4d689` | Pass at pin | Open | Unverified | Disposable OpenEMR FHIR Patient allow/deny |
| [Certa #86](https://github.com/Abel7888/certa/pull/86) · `devin/1795836462-healthcare-h1` | `f9b4145c569dc42813f5f3a638d79f0cd2050dfc` | Pass at pin | Open | Unverified | Disposable H1 runtime, evidence and reviewer |
| [Lab #1](https://github.com/Abel7888/certa-healthcare-lab/pull/1) · `devin/h1-lab-architecture-decision` | `1eee472f95cfc2bac538c1d74c9121b9dc4456f3` | Pass at pin | Open | N/A, design | Dedicated lab ownership and OpenEMR decision recorded |
| [Certa #87](https://github.com/Abel7888/certa/pull/87) · `devin/h1-approved-discharge` | `9b6884e0b9e9ae5353914fa0a4a7aa91a102a14f` | Pass at pin | Open | Unverified | Disposable discharge assessment and reviewer |
| [Lab #3](https://github.com/Abel7888/certa-healthcare-lab/pull/3) · `devin/healthpilot2-approved-discharge` | `5c1befeb2be6eba38992d4e674f32131aff5f291` | Pass at pin | Open | Unverified | Disposable approved discharge and denial |
| [Certa #88](https://github.com/Abel7888/certa/pull/88) · `devin/1795893372-h2-care-coordination` | `a2728ecfc76fa556272a9df56af75e537ad9c6d9` | Pass at pin | Open | Unverified | Disposable task assessment and reviewer |
| [Lab #5](https://github.com/Abel7888/certa-healthcare-lab/pull/5) · `devin/1795893372-healthpilot5-care-coordination` | `ad7ad7bb4a7f45e42b73e46443b92202ce39a144` | Pass at `683623cabc97a69fc7be9ae884ed7215af2c9812` | Open | Unverified | Disposable task, receipt and replay |
| [Certa #89](https://github.com/Abel7888/certa/pull/89) · `devin/h3-follow-up-booking` | `191b242a553e0acee91bd5e4530ed0e06b398a42` | Pass at pin | Open | Unverified | Disposable booking assessment and reviewer |
| [Lab #6](https://github.com/Abel7888/certa-healthcare-lab/pull/6) · `devin/healthpilot6-follow-up-booking` | `a8b8a40bb4faa137f107034a2b4185e92ff08fec` | Pass at `880ad7d47c19ac276f911f09570b7f8fa5c873c8` | Open | Unverified | Disposable booking, recovery and outbox |

1. Preserve fixture #48 by exact commit and retain a reachable ref. The lab uses this fixture through `H1_LAB_ROOT`. The pin works while #48 is open. If landing #48, use a history-preserving merge and verify the pin remains reachable before any branch cleanup.
2. In Certa, land #86 → #87 → #88 → #89, each with its recorded parent. After each merge, point the next PR at the destination branch and inspect its diff, checks and ancestry before landing. The companion lab contract dependencies are #86 + #48 for Lab #1, #87 + #48 for Lab #3, #88 for Lab #5, and #89 for Lab #6.
3. In the healthcare lab, land #1 → #3 → #5 → #6, retaining each handoff. In #5 and #6, the tested executable-to-review-head diff contains only `docs/healthpilot5-handoff.md` or `docs/healthpilot6-handoff.md`, respectively.
4. Review H4.0 atop #6 and record the eventual three source SHAs, tree differences from the pins, image digests, schema, gates and the separate merge, deploy and acceptance records. Prefer a history-preserving landing strategy for both stacks. If repository policy requires a rewrite, retain the old refs, review the retargeted diffs and map the merge candidate's executable trees back to the tested pins before relying on their results.

## Release manifest

| Component | Disposable release input | Hosted promotion record |
| --- | --- | --- |
| Certa Gateway, correlation worker, Registry and web | Certa #89 at the pin above. Service Dockerfiles in `apps/api-gateway`, `apps/correlation-engine`, `apps/registry-service` and `apps/web`. The integrated check ran Gateway and one worker link cycle. Registry/web reviewer evidence comes from the existing component runs. | Record each built image digest, base-image digest, target architecture, SBOM, CI recipe and provenance. Include any ancillary Certa services retained in the approved topology. The local Dockerfiles use moving base tags. |
| Hospital fixture and components | Lab #6 reviewed head with executable SHA above, pinned enterprise checkout, and the H4.0 verifier. `healthpilot2/discharge.txt` SHA-256 `a0744712b99b468df79d79a8876052310a38a2e7f07f7ae3bb2656a1526881e8`. Opaque IDs are generated per run. | Approved portal, Hospital API, per-workload runner and independent collector builds with immutable digests are pending. The local servers are rehearsal components. |
| OpenEMR | `openemr/openemr:7.0.3@sha256:978a4a2ff9652b3448053456756ae9a233c0035e554d6049f2e9b45d3b730ae3` | Record platform digest and the approved durable sites storage and database wiring. |
| OpenEMR clinical DB | `mariadb:10.11@sha256:e5fe75b2b9de0eb9f6f9a4d9c97272fb3a7480e389ccd487a786bab2a12cc0d7` | Confirm private deployment/hosting, backup and restore procedure before selecting provider and SKU. |
| Certa Action and queue stores | `clickhouse/clickhouse-server:25.8@sha256:0152dd511befe6a2c2ef53e930726179669b08116da78500b37c51c96ff5ee77` and `redis:7.2@sha256:8ee762cfc4d740ebe5f1371b108487a129cf5fd68b40156d183fc17f0ae512dc`. ClickHouse initializes a per-run schema from `infra/clickhouse/init`. | Select private TLS endpoints and record versions, retention and recovery settings. The root Compose file includes local defaults and a floating ClickHouse tag. |
| Application databases | Two separate temporary PostgreSQL instances via `pgserver==0.1.0`. Certa uses Alembic. Lab uses the H2/H3 seed DDL for referrals, tasks, slots, bookings, receipts and outbox. H1/discharge use a temporary append-only SQLite decision journal. | Confirm Certa and hospital PostgreSQL engines, migration tool, identities, storage and PITR. Decide and verify the hosted durable discharge receipt store and how its collector reads it. |
| Package inputs | CPython 3.11.18. Node 20.20.2 and `apps/web/package-lock.json` with `npm ci` for a reviewer build. Certa Python requirements live in the four service directories where applicable and `infra/postgres/requirements.txt`. The verifier used Alembic 1.13.0, pgserver 0.1.0, psycopg2-binary 2.9.9. Lab uses `$H1_LAB_ROOT/healthcare/requirements.txt` and `healthpilot5/requirements.txt`. LangGraph 1.0.10, HTTPX 0.28.1, pgserver 0.1.0 and psycopg2-binary 2.9.9. SDK 0.1.0 and shared schemas 1.0.0 come from the Certa source pin. | Freeze the platform-specific transitive, build and toolchain dependencies in the approved build recipe. Record signed image digests or wheel hashes. The included local constraints describe the disposable Python environments. |
| Certa migration | Linear `060 → 061 → 062 → 063`. `061` adds tenant-scoped healthcare evidence and policies, `062` adds document approval, and `063` adds referral approval. H3 uses existing storage. Both the RLS role setup at `021` and earlier finance migrations are dependencies. | Validate one Alembic head and current DB revision. Take a restorable snapshot and run the controlled migration job once before starting the pinned write-capable services. |

### Configuration and compatibility gates

| Boundary | Required configuration |
| --- | --- |
| Gateway, worker and DB | Production environment flag, explicit HTTPS `CORS_ORIGINS`, `JWT_SECRET`, internal service URLs, `APP_USER_DATABASE_URL` for organization-scoped access, `BG_WORKER_DATABASE_URL` for the linker and internal services, and separate `FOUNDER_ADMIN_DATABASE_URL` where that boundary is present. Migration-only `DATABASE_URL` and `RLS_APP_USER_PASSWORD`, `RLS_BG_WORKER_PASSWORD`, `RLS_FOUNDER_ADMIN_PASSWORD` at role bootstrap. Configure `REDIS_URL` and `CLICKHOUSE_HOST/PORT/DATABASE/USER/PASSWORD`; confirm secret-backed TLS and private routing. |
| Hospital and reporting | Approved OpenEMR URL/CA and scoped FHIR credential, and distinct hospital PostgreSQL writer and collector connections. Bind a separate Certa `healthcare_reporter` key to each enrolled runtime or hospital source. Secret inputs go to their owning workload. Publish agent and reviewed identity mappings, owner and policy revision before starting. The lab harness sends generated keys over process stdin and generates scoped local Hospital API tokens. |
| OpenEMR fixture | Enterprise Compose creates random local values for `HC_DB_PASSWORD`, `HC_OPENEMR_DATABASE_PASSWORD` and `HC_OPENEMR_PASSWORD`. The handoff defines the approved fictional fixture and native encounter/document setup. |
| Reviewer | Distinct Gateway and Registry listeners in disposable mode. Set web `GATEWAY_URL` and `REGISTRY_URL` plus `PUBLIC_GATEWAY_URL` as applicable. Verify the effective web config, because local Compose uses `API_GATEWAY_URL` while web reads `GATEWAY_URL`. Use a synthetic `.com` address with a stored password hash where the disposable password login is exercised. Hosted access uses a named organization-scoped reviewer and secure session cookie. |

- Reuse #89's focused H1, discharge, H2, H3, finance capture (26 checks), finance assessment (118 checks), web type-check and six security suite results for these exact executable inputs. The H4.0 merge candidate adds a disposable verifier and planning material in the lab.
- On an affected candidate, run `F2_2_DISPOSABLE_STACK=1 APP_ENV=test python -u verify_f2_2_capture.py` and `F2_3_DISPOSABLE_STACK=1 APP_ENV=test python -u verify_f2_3_assessments.py` from the Gateway directory using the disposable dependencies. Confirm financial Action, assessment, and configured Finding behavior for changed shared paths. Evaluate required F1–F4.4 GitHub gates on the actual candidate. F4.4's pinned private finance lab and read-only access are separate dependencies. Where a finance gate requires unavailable access, keep the gate unverified until its owner can supply an authorized result. Run the six checks listed in Certa's `AGENTS.md` before deployment and as required for auth, scoping, database or network configuration changes. Do not replay hosted finance transactions.
- Run the existing component verifiers for changed behavior and required gates. For web changes, use `npm ci` and `./node_modules/.bin/tsc --noEmit` in `apps/web`. Use the pertinent existing UI checks for changed reviewer or login behavior.

## One disposable journey

Use the published [discharge handoff](../HANDOFF.md), [H2 handoff](healthpilot5-handoff.md) and [H3 handoff](healthpilot6-handoff.md) for the component cases. The H4.0 check composes the existing servers, collectors, request adapters and Certa's H1 verifier setup for one fresh case. It provisions one approved synthetic discharge attachment and one active referral and slot. One deterministic LangGraph state graph advances through read, task and booking after each prior Hospital API success. The case manifest and pinned policy associate the discharge document with the referral. The v2 discharge operation carries the patient/document binding. The v3 and v4 operations carry the explicit referral and instruction binding.

The runtime child has the runtime reporting key and loopback hospital tokens. The hospital harness reads separate committed SQLite/PostgreSQL records through the component read-only collectors, then uses the hospital reporting key. It releases receipts after Certa links all three observations and returns three unknown assessments. A read-only Certa reviewer API must then show both snapshots for each Action. This exercise uses one synthetic Certa agent and reviewed principal mapping across the three steps. Distinct Entra-backed executors are a hosted gate.

Use fresh, loopback Redis and ClickHouse instances at the manifest image digests, with the local disposable ClickHouse user/password configured to match the verifier. Use a local Docker Unix socket and clean component checkouts. Install the two Python environments separately because Certa Gateway and the lab use different HTTPX and Pydantic versions. With `CERTA_ROOT`, `LAB_ROOT` and `H1_LAB_ROOT` set to the checkouts above, and separate venv executables in `CERTA_PYTHON` and `H4_LAB_PYTHON`, install:

```sh
"$CERTA_PYTHON" -m pip install -r "$LAB_ROOT/release/certa-disposable.txt"
"$H4_LAB_PYTHON" -m pip install -c "$LAB_ROOT/release/lab-disposable.txt" \
  -r "$H1_LAB_ROOT/healthcare/requirements.txt" -r "$LAB_ROOT/healthpilot5/requirements.txt" \
  -e "$CERTA_ROOT/packages/shared-schemas" -e "$CERTA_ROOT/packages/sdk-python"
```

From the Gateway directory, with `REDIS_PORT` and `CLICKHOUSE_PORT` set to the published loopback ports of those fresh containers, run:

```sh
export APP_ENV=test H1_DISPOSABLE_STACK=1
export H1_LAB_ROOT=/absolute/path/to/pinned/enterprise-lab
export H4_LAB_PYTHON=/absolute/path/to/hospital-venv/bin/python
export REDIS_HOST=127.0.0.1 REDIS_PORT
export REDIS_URL="redis://127.0.0.1:$REDIS_PORT/0"
export CLICKHOUSE_HOST=127.0.0.1 CLICKHOUSE_PORT
export CLICKHOUSE_USER=default CLICKHOUSE_PASSWORD=default
export TMPDIR="$(mktemp -d)"
export XDG_RUNTIME_DIR="$TMPDIR/runtime"
mkdir -m 700 "$XDG_RUNTIME_DIR"
PYTHONPATH="$PWD" /absolute/path/to/certa-venv/bin/python -u \
  /absolute/path/to/healthcare-lab/release/verify_journey.py
```

Use fresh temp space for Certa's embedded database and remove it and the two disposable containers after the verifier exits. The hospital lab tears down its private Compose project and temporary database and journal. Retain the `H4_EVIDENCE` line as synthetic verification evidence. It includes the opaque case and patient/referral/document/task/slot/appointment references, exact observation/Action/fingerprint chains, both source IDs, hospital receipt IDs, pinned policy revision and the earlier/later assessment IDs. Check also for an independent active-booking count of one, matching hospital receipt lineage, absence of clinical text and zero automatic Findings.

The H4.0 disposable run passed at the stated component pins. The reviewer API returned three distinct Actions and six snapshots. Each unknown assessment was preserved when its satisfied successor was appended. One active booking and zero automatic Findings were verified. Browser and cross-tenant component results are carried forward from H1–H3. The H4.0 test did not run a new browser walkthrough.

### Execution model

LangGraph dispatch and branching, hospital predicates and transactions, source reads, exact Action projection, fingerprinting and assessment evaluation run deterministically over their inputs. Timestamps and generated synthetic IDs vary per run. There is no LLM invocation in the release journey. If a later phase introduces one, pin the provider/model snapshot and prompt/tool schemas, restrict tool permissions, record decoding settings such as temperature, and report its results and reproducibility limits separately from hospital receipts and deterministic acceptance.
