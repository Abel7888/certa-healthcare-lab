# H4.1 three-executor healthcare rehearsal

H4.1 runs a new disposable case on the accepted [H4.0 release candidate](h4-0-release.md). The Certa contracts, H1–H3 components and original H4.0 verifier are preserved at their reviewed inputs. The [readiness matrix](h4-0-hosted-readiness.md#h41-executor-readiness) tracks hosted prerequisites separately.

| Local runtime | Permitted hospital operation for the case | Certa identity and ownership |
| --- | --- | --- |
| Patient Services | Read the approved OpenEMR discharge document | `h41-patient-services` · Synthetic Patient Services Lead |
| Care Coordination | Commit the approved instruction to a task | `h41-care-coordination` · Synthetic Care Coordination Lead |
| Scheduling | Book the slot using the committed task | `h41-scheduling` · Synthetic Scheduling Lead |

Each Certa registration has a distinct synthetic principal, reviewed relationship, runtime source/key, hospital source/key and patient-scope policy revision. The staff requester and synthetic tenant are shared. The requester reference is runtime-reported. The executor mapping is a manually reviewed service-principal relationship at action time, and Certa snapshots the registration's accountable business owner.

Deterministic LangGraph dispatch starts one child process per stage. Each child receives one hospital URL and role-scoped bearer, one Certa runtime key, and its own identity and opaque handoff over stdin. The parent holds the disposable credential set. The hospital case gate validates the bearer for the requested route and checks the case, patient, approved document and, on task and booking, referral. Backend Hospital APIs still perform the H1–H3 business checks and record the actual effects. The discharge contract contains patient/document fields. The rehearsal manifest carries the case/referral across all three stages. The v3 task and v4 booking carry the referral explicitly. The handoff into booking includes the task returned by the hospital and its exact operation ID.

An independent local collector child reads the committed OpenEMR decision journal through a read-only SQLite connection, plus task receipts and the booking outbox using a dedicated PostgreSQL read role. It receives the three hospital-source keys and no runtime keys or hospital operation bearers. Certa receives those receipts after the initial unknown assessments are observed. H4.1 demonstrates application-level process and credential scoping in a disposable environment. The processes share the lab machine and OS user. Hosted network isolation, secret-store policy, operator separation and live Entra token validation remain gates.

## Verification

Use the [H4.0 environment and image pins](h4-0-release.md#one-disposable-journey). H4.0 lab [PR #7](https://github.com/Abel7888/certa-healthcare-lab/pull/7) at `e0003a2e32fa5c95349b29378391dd2f7c8a3004` is the lab base. The verifier checks the protected executable trees before starting.

| Dependency | Tested source |
| --- | --- |
| [Certa H3 PR #89](https://github.com/Abel7888/certa/pull/89) | `191b242a553e0acee91bd5e4530ed0e06b398a42` |
| [Enterprise lab fixture PR #48](https://github.com/Abel7888/certa-enterprise-lab/pull/48) | `83fdbf78ff00926bdb52c9c852db5cc369b4d689` |
| [Healthcare lab H3 PR #6](https://github.com/Abel7888/certa-healthcare-lab/pull/6) | Executable `a8b8a40bb4faa137f107034a2b4185e92ff08fec` and documentation successor `880ad7d47c19ac276f911f09570b7f8fa5c873c8` |
| H4.1 executable | `a9c364e8dfb80bc8d881aac3071c5c6cae8259a9`. The shell and reviewer runs used these exact file bytes before commit. |

Use the same fresh loopback Redis and ClickHouse settings, disposable environment flags, `H1_LAB_ROOT`, `H4_LAB_PYTHON` and unique writable `TMPDIR` and `XDG_RUNTIME_DIR` as H4.0. Run this command from the healthcare lab root with `CERTA_ROOT` and `CERTA_PYTHON` set:

```sh
PYTHONPATH="$CERTA_ROOT/apps/api-gateway" "$CERTA_PYTHON" -u -m release.verify_executors
```

Record the `H41_EVIDENCE` line. It includes the case, patient, referral, document version, task, appointment, hospital count and the exact per-executor operation, observation, Action fingerprint, assessment, policy and receipt chain. Each replay of the verifier creates a fresh synthetic case.

| Focused check | Disposable result |
| --- | --- |
| One authorized read, task and booking | Three independent process IDs and three distinct observations/Actions/fingerprints, linked by both prior operation IDs and the committed task evidence. |
| Unauthorized hospital requests | All 14 returned generic HTTP 403: six cross-role calls, three substituted cases, three substituted patients and two substituted referrals. The alternate referral is active, for the same patient and approved attachment. Hospital stores retained one discharge receipt, task, appointment, slot reservation and booking outbox event, plus one operation per write stage. |
| Certa credentials and tenant isolation | Every agent's runtime key was rejected for other agents' writes and observation reads. Each hospital key was rejected for the other agents' receipts. The foreign tenant could not read the Action histories. The Certa workspace retained only three observations and three receipts, with zero automatic Findings. |
| Evidence and attribution | Three unknown snapshots were preserved and three satisfied snapshots appended. Stored sources, exact fingerprints, per-agent policies and synthetic reviewed identities matched. Clinical text stayed out of Certa. |
| Populated reviewer | A non-admin reviewer opened all three Activity entries. All three Action histories and six assessments matched the API and verifier before and after full reload, with distinct owners and Manual / Customer Confirmed provenance. The generic Activity summary continues to show Unavailable and zero counts. |
| Regression scope | The focused H4.1 run passed 40 checks. All six required Certa security suites passed on the pinned checkout. The cross-tenant sweep used the initialized loopback ClickHouse schema for the authorized evidence export. H1–H3 component and finance results carry forward at their unchanged pins. H4.1 adds no Certa product or schema changes. |

H4.1 uses no model calls. Each role, decision and handoff is deterministic over its inputs. Generated IDs and timestamps vary per run.
