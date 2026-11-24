# CES S3 live suites

Pytest modules under this tree exercise CES S3 (NooBaa NSFS on IBM Storage Scale).

## Documentation (required reading)

| Doc | Purpose |
|-----|---------|
| [docs/s3-test-cases/](../../docs/s3-test-cases/README.md) | **Manual TC manuals** — full commands, expected results, validation, acceptance, cleanup |
| [docs/s3-test-coverage.md](../../docs/s3-test-coverage.md) | Plan-ID ↔ pytest status |
| [docs/s3-ces-s3-inventory.md](../../docs/s3-ces-s3-inventory.md) | External `ces_s3` → zypper mapping |

## Docstring convention

Every test function docstring must include:

1. **TC ID** (`S3-TC-xxx`) matching `docs/s3-test-cases.md`
2. **Objective** — one sentence
3. **Prerequisites** — beyond common live S3 env (or `Common live S3` if none)
4. **Validates** — what is asserted
5. **Acceptance** — pass criteria (and skip conditions when gated)

Module docstrings name the suite, markers, and TC ID range.

Do not ship smoke-only tests (no assert beyond “no exception”).

## Step logging

Use ``tests.s3._support.step(...)`` for short TC phase lines (create / verify / cleanup).
Those sit under pytest ``TEST START`` / ``TEST END`` and above library/SSH detail so
Jenkins shows *what the case is doing*, not only remote argv. Do not log secrets.
``library/s3/client.py`` also emits INFO for each S3 API helper call (ListBuckets,
PutObject, GetObject, multipart, policy, versioning, lifecycle, and the other helpers).

``ceph-zypper run-tests`` enables ``-s`` by default so these lines print once via
our console formatter. Do not also pass ``--log-cli-level`` (that duplicates INFO
and adds ``live log setup/call`` chrome).
