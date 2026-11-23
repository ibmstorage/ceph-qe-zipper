# CES S3 test coverage

Live suites live under `tests/s3/`. Test **function names describe behavior**; plan IDs below are for coverage traceability only (not embedded in pytest node names).

Markers: `s3`, `sanity`, `integrity`, `auth`, `security`, `multiprotocol`, `e2e`, `load`, `gpfs` (POSIX side).

## Sanity — `tests/s3/sanity/test_s3_io.py`

| Plan ID(s) | Pytest name | What it covers |
|------------|-------------|----------------|
| S3-001 | `test_endpoint_lists_buckets` | ListBuckets against CES endpoint |
| S3-003, S3-005 | `test_head_default_bucket` | HeadBucket + bucket appears in list |
| S3-101, S3-102, S3-110, S3-111, S3-115 | `test_put_get_head_list_delete` | Put / Get / Head / List / Delete object |
| S3-114 | `test_copy_object` | CopyObject within bucket |
| S3-117 | `test_multi_object_delete` | DeleteObjects (multi-key) |
| — | `test_checksum_round_trip` | SHA-256 body round-trip |

## Integrity — `tests/s3/integrity/test_s3_integrity.py`

| Plan ID(s) | Pytest name | What it covers |
|------------|-------------|----------------|
| S3-103, S3-104 | `test_zero_byte_object` | Empty object put/get |
| S3-105 | `test_binary_integrity` | Random binary + SHA-256 |
| S3-106, S3-107 | `test_large_object` | ~8 MiB object integrity |
| S3-108, S3-109 | `test_overwrite_object` | Overwrite same key |

## Auth — `tests/s3/auth/test_s3_auth.py`

| Plan ID(s) | Pytest name | What it covers |
|------------|-------------|----------------|
| S3-301 | `test_valid_credentials` | Deploy account keys can PutObject |
| S3-302 | `test_invalid_access_key` | Bad access key → ClientError |

## Accounts — `tests/s3/accounts/test_s3_accounts.py`

| Plan ID(s) | Pytest name | What it covers |
|------------|-------------|----------------|
| S3-A01, S3-A02 | `test_account_list_includes_setup` | `mms3 account list` + key parse |
| S3-A04 | `test_account_keys_work_for_api` | Keys usable for put/get |
| S3-A05, S3-A06 | `test_second_account_isolation` | Second account cannot write primary bucket |
| S3-A20, S3-A21 | `test_account_scale_n` | Create N accounts + bucket + put (`load`) |

## Security / transport — `tests/s3/security/test_s3_transport.py`

| Plan ID(s) | Pytest name | What it covers |
|------------|-------------|----------------|
| — | `test_http_put_get` | HTTP `:6001` put/get (needs `ALLOW_HTTP=true`) |
| — | `test_https_put_get` | HTTPS `:6443` put/get (verify off for lab certs) |

## Multiprotocol — `tests/s3/multiprotocol/test_s3_posix.py`

| Plan ID(s) | Pytest name | What it covers |
|------------|-------------|----------------|
| S3-401 | `test_s3_to_posix` | S3 put → visible on GPFS client path |
| S3-411 | `test_posix_to_s3` | POSIX write → S3 get |

## E2E — `tests/s3/e2e/test_s3_customer_scenarios.py`

| Plan ID(s) | Pytest name | What it covers |
|------------|-------------|----------------|
| — | `test_e2e_app_object_store_happy_path` | Deploy account → put → hash → list → delete |
| — | `test_e2e_multi_account_isolation_smoke` | Primary tenant can use its bucket |

## Not yet automated

Plan areas still open (add rows here when implemented): multipart upload suites, versioning, lifecycle/notifications, HA failover, performance/load beyond `test_account_scale_n`, deep TLS/cert negative cases.

When adding a suite, update this table in the **same change** as the test.
