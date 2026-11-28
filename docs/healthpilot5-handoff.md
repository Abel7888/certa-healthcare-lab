# Healthpilot5 Care Coordination handoff

The Hospital API owns the task operation. The healthcare lab’s PostgreSQL database is the authoritative store for the seeded referral, task, and hospital receipt. OpenEMR supplies the actual instruction bytes through the pinned discharge fixture. The referral is seeded in lab PostgreSQL as a synthetic association to the OpenEMR instruction.

| Dependency | Pin |
| --- | --- |
| Certa H2 | [`a2728ecfc76fa556272a9df56af75e537ad9c6d9`](https://github.com/Abel7888/certa/commit/a2728ecfc76fa556272a9df56af75e537ad9c6d9) |
| Healthpilot5 executable | [`ad7ad7bb4a7f45e42b73e46443b92202ce39a144`](https://github.com/Abel7888/certa-healthcare-lab/commit/ad7ad7bb4a7f45e42b73e46443b92202ce39a144) |
| Certa discharge parent | [`9b6884e0b9e9ae5353914fa0a4a7aa91a102a14f`](https://github.com/Abel7888/certa/commit/9b6884e0b9e9ae5353914fa0a4a7aa91a102a14f) |
| Healthcare lab discharge parent | [`5c1befeb2be6eba38992d4e674f32131aff5f291`](https://github.com/Abel7888/certa-healthcare-lab/commit/5c1befeb2be6eba38992d4e674f32131aff5f291) |
| Enterprise H1 fixture | [`83fdbf78ff00926bdb52c9c852db5cc369b4d689`](https://github.com/Abel7888/certa-enterprise-lab/tree/83fdbf78ff00926bdb52c9c852db5cc369b4d689/healthcare) |

The [discharge handoff](../HANDOFF.md) pins OpenEMR, MariaDB and the approval digest. Python 3.11 and LangGraph 1.0.10 run the workflow. The local PostgreSQL dependencies are pinned in the healthpilot5 requirements. The rehearsal starts a separate temporary PostgreSQL instance and destroys its data on exit.

## Rehearse with synthetic records

Use a local Docker Unix socket and separate clean checkouts of the pins. From the healthcare lab, install the fixture, workflow and database dependencies and run the standalone checks.

```sh
python -m pip install -r "$H1_LAB_ROOT/healthcare/requirements.txt" \
  -r healthpilot5/requirements.txt -e "$CERTA_ROOT/packages/sdk-python"
python -m healthpilot5.rehearse
```

The lab expects one task under concurrent identical requests, the original task after restarting the Hospital API, conflict on changed input under the same operation ID, and zero task effects for every denial. Successful replay requires the current patient assignment. A transient OpenEMR failure reserves the operation ID and request digest. The identical request can retry against OpenEMR and produce a terminal receipt once the hospital makes a decision. The lab also forces a receipt insert failure after the task insert and checks the entire transaction rolls back.

The independent collector reads the committed receipts and verifies the single persisted task over a separate PostgreSQL connection. Runtime and hospital reports use different Certa credentials.

Use Certa’s disposable Redis, ClickHouse, Python and RLS setup for the joint verifier. From the Certa API Gateway directory, with `H1_LAB_ROOT` exported to the pinned enterprise checkout:

```sh
export H1_DISPOSABLE_STACK=1 APP_ENV=test
export H2_LAB_ROOT="/absolute/path/to/certa-healthcare-lab"
export H2_LAB_PYTHON="/absolute/path/to/lab/venv/bin/python"
export H2_INSTRUCTION_VERSION="sha256-$(sha256sum "$H2_LAB_ROOT/healthpilot2/discharge.txt" | cut -d ' ' -f 1)"
python -u verify_healthcare_h2.py
```

The `HOSPITAL` line records the authoritative count and replay results. Each `EVIDENCE` line binds the operation, observation, Action, fingerprint, earlier and later assessments, pinned policy revision, and independent receipt. For browser verification, give embedded PostgreSQL its own writable `XDG_RUNTIME_DIR` and keep the disposable Gateway and Registry alive after the six evidence lines. From Systems → synthetic agent → Activity, expand the committed task and a denied request. Compare the exact references, instruction digest and assessment IDs with the joint evidence before and after reload. The generic Activity status can show “Unavailable”. The expanded healthcare panel shows the hospital decision and assessment history.

The task endpoint is a disposable rehearsal with synthetic data. Hosted Entra verification, independently operated hosted evidence collection, staff portal integration, and appointment booking remain outside this slice.
