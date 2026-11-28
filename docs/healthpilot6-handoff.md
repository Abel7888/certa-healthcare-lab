# Healthpilot6 Scheduling handoff

The healthcare lab PostgreSQL database is authoritative for the seeded referrals, committed coordination tasks, slots, appointments, reservations, hospital receipts and audit outbox. The pinned OpenEMR fixture supplies the instruction bytes that the H2 task endpoint verifies before committing each prerequisite task.

| Dependency | Accepted pin |
| --- | --- |
| [Certa H2 #88](https://github.com/Abel7888/certa/pull/88) | `a2728ecfc76fa556272a9df56af75e537ad9c6d9` |
| [Healthpilot5 #5](https://github.com/Abel7888/certa-healthcare-lab/pull/5) | `683623cabc97a69fc7be9ae884ed7215af2c9812` |
| Healthpilot5 executable | `ad7ad7bb4a7f45e42b73e46443b92202ce39a144` |
| [Enterprise H1 fixture #48](https://github.com/Abel7888/certa-enterprise-lab/pull/48) | `83fdbf78ff00926bdb52c9c852db5cc369b4d689` |
| [Certa H3 #89](https://github.com/Abel7888/certa/pull/89), tested | `191b242a553e0acee91bd5e4530ed0e06b398a42` |
| [Healthpilot6 #6](https://github.com/Abel7888/certa-healthcare-lab/pull/6), tested executable | `a8b8a40bb4faa137f107034a2b4185e92ff08fec` |

The [Healthpilot5 handoff](healthpilot5-handoff.md) records the OpenEMR 7.0.3 and MariaDB 10.11 image digests and the approved synthetic attachment digest. The follow-up review of Healthpilot5 #5 passed with zero open findings.

## Hospital operation

Authenticated `POST /v1/follow-up-bookings` checks the current assignment, referral and committed task, including exact instruction hash, then validates slot eligibility. Booking, slot reservation, attempt receipt and audit-outbox event commit together. PostgreSQL uniqueness enforces one booking per referral and one reservation per slot. The pilot models committed bookings as active for their lifetime.

The caller supplies a stable `booking_operation_id` and sets `operation_id` separately for each attempt. Repeating the same attempt returns its original response while the patient assignment remains active. A new attempt for the same logical operation and same inputs returns the same appointment and references the first attempt. Changed inputs under either reused ID conflict. Terminal prerequisite denials bind the logical operation, so a fresh intent after fixing prerequisites has a fresh logical ID.

When a create response is lost, the LangGraph workflow reports the original attempt as unknown, then calls `POST /v1/follow-up-bookings/reconcile` with the same logical operation and prerequisites and a fresh attempt ID. Reconciliation reads the original operation, records the new attempt independently, and has no booking write path. An absent original yields 404 and remains unknown because the create may still be in flight. A later lookup uses the same logical operation and a fresh attempt ID. Hospital denial responses omit appointment details.

The independent collector opens a read-only repeatable-read transaction. It reads committed receipts from the audit outbox and separately counts active bookings for the patient and referral of a confirmed appointment. The workflow has access to the Hospital API and the runtime reporting key. The collector uses a separate hospital reporting key.

## Disposable rehearsal

Use the dependencies and local Docker socket from Healthpilot5. From the healthcare lab with `H1_LAB_ROOT` set to the pinned enterprise checkout and the lab venv active:

```sh
python -O -m healthpilot6.rehearse
```

The standalone run creates only synthetic data. It expects three bookings and three reservations across the timeout/recovery, concurrent replay and competing-slot scenarios. It also checks prerequisite and duplicate denials, changed inputs, restart replay, audit receipts and a forced receipt failure that leaves every booking write rolled back.

Use Certa’s disposable Redis, ClickHouse, Python and RLS setup for the joint verifier. From Certa’s API Gateway directory:

```sh
export H1_DISPOSABLE_STACK=1 APP_ENV=test
export H3_LAB_ROOT="/absolute/path/to/certa-healthcare-lab"
export H3_LAB_PYTHON="/absolute/path/to/lab/venv/bin/python"
export H3_INSTRUCTION_VERSION="sha256-$(sha256sum "$H3_LAB_ROOT/healthpilot2/discharge.txt" | cut -d ' ' -f 1)"
python -u verify_healthcare_h3.py
```

The joint verifier waits for all runtime-only assessments before enabling outbox collection. It emits 16 `EVIDENCE` lines, each with exact Action, fingerprint, observation, assessment, policy and receipt IDs. For the reviewer walkthrough, keep the disposable Gateway and Registry running while viewing the timeout, reconciliation, replay and denial. Compare the two assessment snapshots per Action with the API before and after a full reload.

## Disposable acceptance

The standalone and joint verifiers passed. PostgreSQL held three bookings, three slot reservations and 16 outbox receipts. The authorized referral held one active booking across a lost response, reconciliation and replay. The competing slot admitted one booking. Prerequisite denials, duplicate denial, changed-input conflict, restart replay, early lookup and receipt-failure rollback met their expected outcomes. Certa linked 16 attempts and retained their earlier assessments beside 16 later snapshots. The timeout and early lookup retained caller-unknown outcomes. No automatic Findings were created.

All 16 reviewer histories and 32 rendered assessment snapshots agreed with the verifier before and after reload. Generic Activity cards can show “Unavailable” and zero outcomes. Use a synthetic reviewer address with a validator-accepted domain, such as the local fixture’s `.com` address. The `.test` address triggered a login validation-rendering error during setup.

H1, approved discharge, H2, focused F2.2/F2.3 finance regressions, web type checking and all six required Certa security suites passed. Hosted Entra compatibility and independently operated hosted evidence collection remain pending.
