# CES S3 + Zipper/ZGW live suites

Pytest modules under this tree exercise S3 against:

| Backend | How to select | Tree |
|---------|---------------|------|
| **CES NooBaa** | `-m "s3 and sanity"` / `-m "s3 and e2e"` / … | `tests/s3/<suite>/` |
| **Zipper / ZGW** | `-m zipper` (all) or `-m zipper_<suite>` | `tests/s3/zipper_<suite>/` |

Same TC bodies are shared where possible. Zipper fixtures remap `s3_client` /
`ces_addresses` / credentials to `run.yaml` `zipper.endpoint` + `testid`.

```bash
# Everything Zipper can run:
ceph-zypper run-tests \
  --context deployments/infra/scale/scale-ocpvirt-ces.yaml \
  --env-name my-run \
  -m zipper

# One suite:
ceph-zypper run-tests ... -m zipper_multipart
```

**Zipper-native parity:** `zipper_accounts` uses `radosgw-admin` + identity bind
(not `mms3`). `zipper_security` covers HTTP `:8000` and HTTPS `:8443` (lab
self-signed). CES VIP `:6001` / `:6443` and `mms3` stay under plain `-m s3`.

## Documentation (required reading)

| Doc | Purpose |
|-----|---------|
| [docs/s3-test-cases/](../../docs/s3-test-cases/README.md) | **Manual TC manuals** — full commands, expected results, validation, acceptance, cleanup |
| [docs/s3-test-coverage.md](../../docs/s3-test-coverage.md) | Plan-ID ↔ pytest status |
| [docs/s3-ces-s3-inventory.md](../../docs/s3-ces-s3-inventory.md) | External `ces_s3` → zypper mapping |
| [docs/zipper-nsfs.md](../../docs/zipper-nsfs.md) | Zipper bring-up + run-tests markers |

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

Pass ``ceph-zypper run-tests … -s`` for live console lines (do not use ``-- -s``). Without ``-s``,
pytest capture hides them (``--log-file`` still has DEBUG). Do not use
``--log-cli-level`` (duplicates INFO). Console logging follows current
``sys.stderr`` so capture works; TEST START/END write a raw newline before
the formatted banner so ``-v`` nodeids do not mash onto that line with ``-s``.
