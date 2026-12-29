# CES S3 (NooBaa on IBM Storage Scale) — test coverage tracker

Live suites: `tests/s3/`. Pytest **names describe behavior**; plan IDs are for
traceability only (reference: *S3 test plan for IBM Storage Scale*).

| Doc | Use |
|-----|-----|
| **[s3-test-cases/](s3-test-cases/README.md)** | **Manual TC manuals** — full commands, expected results, validation, acceptance, cleanup |
| [s3-ces-s3-inventory.md](s3-ces-s3-inventory.md) | External `ces_s3` method → zypper mapping (`pending` until ported) |
| This file | Plan-ID ↔ pytest status tracker |

**Status legend:** `built` · `partial` · `pending` · `gated` / `skip-if-unsupported` (API or topology absent).

**Validation rules (required):** arrange ephemeral resources → act via `library/` → assert content hash and/or list membership and/or expected error and/or config value → `finally` cleanup (and config restore when mutated). Smoke-only (no assert beyond “no exception”) is not done.

**Dual-plane (CES S3 on Scale):** client S3 API success alone is incomplete. Manual manuals require Scale-side checks (`mms3` / `mmces` / GPFS object hash + uid:gid) — see [s3-test-cases/00b-scale-cluster-validation.md](s3-test-cases/00b-scale-cluster-validation.md). Automated multiprotocol + account admin suites already hit Scale; expanding FS cross-checks into more API suites is follow-on work.

Update **this file**, the matching suite file under [s3-test-cases/](s3-test-cases/README.md), **and** the inventory (when ces_s3-mapped) in the **same change** as any new/removed S3 live test.

Markers: `s3`, `sanity`, `integrity`, `multipart`, `auth`, `security`, `policy` (via auth+security), `multiprotocol`, `concurrency`, `versioning`, `lifecycle`, `performance`, `e2e`, `load`, `gpfs`, `tier1`, `ha`, plus Zipper twins `zipper` / `zipper_<suite>` (see [zipper-nsfs.md](zipper-nsfs.md)).

---

## How to run (step by step)

```bash
# P0 every deploy (already green on lab)
-m "s3 and (sanity or integrity or e2e or security)"

# Phase 2 — multipart + auth/policy
-m "s3 and (multipart or auth)"

# Phase 3 — Scale interop (needs GPFS client)
-m "s3 and multiprotocol"

# Phase 5 — concurrency / light load
-m "s3 and (concurrency or load)"

# Feature-dependent (skip if API missing)
-m "s3 and (versioning or lifecycle)"

# Dedicated perf probes
-m "s3 and performance"

# Everything under tests/s3 (CES NooBaa)
-m s3

# Same portable suites against Zipper/ZGW (:8000/:8443 testid)
-m zipper
```

**Zipper parity:** every CES S3 package under `tests/s3/<suite>/` has
`tests/s3/zipper_<suite>/`. Shared case modules where possible;
`zipper_accounts` is Zipper-authored against `radosgw-admin` (behavioral parity
with CES `mms3`); `zipper_security` covers HTTP + HTTPS on the GPFS client.
---

## Built now — what each test evaluates

### Sanity — `tests/s3/sanity/test_s3_io.py`

| Plan ID(s) | Status | Pytest | Evaluates |
|------------|--------|--------|-----------|
| S3-001, S3-004 | built | `test_endpoint_lists_buckets` | CES endpoint answers `ListBuckets` |
| S3-003, S3-005 | partial | `test_head_default_bucket` | Deploy-time bucket `HeadBucket` + listed (CreateBucket not exercised) |
| S3-101,102,110,111,115 | built | `test_put_get_head_list_delete` | Put/Get/Head/List/Delete round-trip |
| S3-114 | built | `test_copy_object` | In-bucket `CopyObject` content match |
| S3-117 | built | `test_multi_object_delete` | `DeleteObjects` clears keys |
| S3-107 | built | `test_checksum_round_trip` | SHA-256 of body survives put/get |
| S3-112 (range) | built / skip-if-unsupported | `test_get_object_byte_range` | GetObject `Range` slices + out-of-range error |
| S3-113 (listing) | built | `test_list_objects_prefix_and_delimiter` | Prefix filter + delimiter CommonPrefixes |
| S3-006–011 (names) | built / skip-if-unsupported | `test_bucket_name_validation` | Valid CreateBucket + invalid DNS names rejected |
| S3-118 (keys) | built | `test_object_key_name_validation` | Safe/special keys round-trip; empty key rejected |
| Conditional delete | built / skip-if-unsupported | `test_conditional_delete_if_match` | DeleteObject IfMatch wrong/right ETag |
| Metadata | built | `test_put_get_user_metadata` | Put Metadata → Head Metadata |
| Content-Type | built | `test_put_get_content_type` | ContentType round-trip via Head |
| Object tagging | built / skip-if-unsupported | `test_object_tagging_put_get_delete` | Put/Get/Delete object tags |
| Missing key | built | `test_get_and_head_missing_object` | Get/Head missing → ClientError |
| Sized puts | built | `test_put_get_multiple_object_sizes` | 1 B … 1 MiB SHA-256 + ContentLength |
| List MaxKeys | built | `test_list_objects_respects_max_keys` | MaxKeys=2 caps page; full list = 5 |

*(Extra IO TCs live in the same sanity module `test_s3_io.py`.)*

### Integrity — `tests/s3/integrity/test_s3_integrity.py`

| Plan ID(s) | Status | Pytest | Evaluates |
|------------|--------|--------|-----------|
| S3-103,104 | built | `test_zero_byte_object` | Empty object put/get |
| S3-105 | built | `test_binary_integrity` | Random binary + SHA-256 |
| S3-106,107 | built | `test_large_object` | ~8 MiB integrity |
| S3-108,109 | built | `test_overwrite_object` | Overwrite same key; new content wins |
| ChecksumAlgorithm | built / skip-if-unsupported | `test_put_with_checksum_algorithm_sha256` | Put with ChecksumAlgorithm=SHA256 |
| Unicode + copy overwrite | built | `test_unicode_body_and_copy_overwrite` | UTF-8 body; CopyObject replaces dest |

### Multipart — `tests/s3/multipart/test_s3_multipart.py` *(new)*

| Plan ID(s) | Status | Pytest | Evaluates |
|------------|--------|--------|-----------|
| S3-201…206 | built / skip-if-unsupported | `test_multipart_initiate_upload_parts_list_complete_integrity` | Create MPU, upload parts (incl. reorder), ListParts, Complete, SHA-256 |
| S3-207,208 | built | `test_multipart_abort_and_list_incomplete` | List incomplete uploads; Abort removes upload |
| S3-209 | built | `test_multipart_retry_same_part_number` | Re-upload same PartNumber; last body wins |
| S3-210 | built | `test_multipart_invalid_part_number_rejected` | PartNumber `0` → ClientError |
| S3-211,212 | built | `test_multipart_complete_with_missing_part_fails` | Complete with missing part → error |
| S3-213 | partial | (covered by initiate…integrity with >5MiB parts) | Large-ish MPU via 5 MiB parts |
| S3-214 | built | `test_multipart_concurrent_parts` | Concurrent UploadPart then complete |
| S3-215 | built / skip-if-unsupported | `test_multipart_part_copy_from_existing_object` | UploadPartCopy when supported |
| MPU cancel → fresh complete | built / skip-if-unsupported | `test_multipart_abort_then_fresh_complete` | Abort mid-MPU then successful re-upload |

### Auth — `tests/s3/auth/`

| Plan ID(s) | Status | Pytest | Evaluates |
|------------|--------|--------|-----------|
| S3-301 | built | `test_valid_credentials` | Deploy keys can PutObject |
| S3-302 | built | `test_invalid_access_key` | Bad access key → ClientError |
| S3-303 | built | `test_invalid_secret_key` | Bad secret → ClientError |
| S3-304 | built | `test_missing_credentials` | Empty keys rejected |
| S3-305,306 | built | `test_tampered_signature_rejected` | Corrupted secret / bad signature |
| S3-307,308 | partial | `test_foreign_account_denied_on_primary_bucket` | Non-owner principal denied write |
| S3-309 | pending | — | True read-only role (needs IAM-like setup) |
| S3-310 | built | `test_authorized_write_still_works` | Owner write still allowed |
| S3-311 | pending | — | Credential revocation via mms3 |

### Accounts — `tests/s3/accounts/` (Scale `mms3`)

| Plan ID(s) | Status | Pytest | Evaluates |
|------------|--------|--------|-----------|
| S3-A01,A02 | built | `test_account_list_includes_setup` | `mms3 account list` + key parse |
| S3-A04 | built | `test_account_keys_work_for_api` | Keys usable for put/get |
| S3-A05,A06 / S3-012 | built | `test_second_account_isolation` | Second account cannot write primary bucket |
| S3-A20,A21 | built | `test_account_scale_n` (`load`) | N ephemeral accounts/buckets + put |
| ces_s3 S3acc* (batch) | partial | `test_s3_account_admin.py` | Create/list/delete/IO, negatives, key+path update — see inventory for per-id status |

### Bucket policy — `tests/s3/policy/test_s3_bucket_policy.py` *(new)*

| Plan ID(s) | Status | Pytest | Evaluates |
|------------|--------|--------|-----------|
| S3-312 | built / skip-if-unsupported | `test_bucket_policy_deny_blocks_then_allow_after_delete` | Object Get/Put Deny blocks Get; delete restores (never Deny `s3:*`) |
| S3-313…315 | built / skip-if-unsupported | `test_bucket_policy_put_get_delete` | Put/Get/DeleteBucketPolicy; AccessDenied → skip |
| Invalid / multi-statement | built / skip-if-unsupported | `test_bucket_policy_invalid_document_rejected`, `test_bucket_policy_multi_statement_round_trip` | Bad JSON rejected; multi Deny Sids |
| CORS | built / skip-if-unsupported | `test_bucket_cors_put_get_delete` | Put/Get/Delete CORS |
| ACL / Object Lock smoke | built / skip-if-unsupported | `test_bucket_and_object_acl_get_smoke`, `test_object_lock_configuration_get_smoke` | Get ACL; lock config (expect skip on NSFS) |

### Security / transport — `tests/s3/security/test_s3_transport.py`

| Plan ID(s) | Status | Pytest | Evaluates |
|------------|--------|--------|-----------|
| TLS-HTTP | built | `test_http_put_get` | HTTP `:6001` put/get when `ALLOW_HTTP=true` |
| TLS-HTTPS | built | `test_https_put_get` | HTTPS `:6443` put/get (verify off) |
| Cert negatives | pending | — | Invalid/expired/hostname mismatch |

### Multiprotocol — `tests/s3/multiprotocol/test_s3_posix.py`

| Plan ID(s) | Status | Pytest | Evaluates |
|------------|--------|--------|-----------|
| S3-401 | built | `test_s3_to_posix` | S3 put → file on GPFS client path |
| S3-411 | built | `test_posix_to_s3` | POSIX write → S3 get |
| S3-402…415 | pending | — | Overwrite/delete/metadata/prefix variants |
| S3-421…454 | pending | — | S3↔NFS / S3↔SMB (needs those protocols) |

### Concurrency — `tests/s3/concurrency/test_s3_concurrency.py` *(new)*

| Plan ID(s) | Status | Pytest | Evaluates |
|------------|--------|--------|-----------|
| S3-503,505 | built | `test_concurrent_put_distinct_keys` | Parallel PUT distinct keys |
| S3-504 | built | `test_concurrent_get_distinct_keys` | Parallel GET |
| S3-506 | built | `test_concurrent_put_same_key_last_writer_wins` | Same-key race → one writer’s body |
| S3-509 | built | `test_mixed_put_get_list_delete` | Mixed concurrent ops |
| S3-510 | built | `test_many_small_objects` | 40 small objects under prefix |
| S3-501,502,507,508,511…514 | pending | — | Longer / multi-client / stress levels |

### Versioning — `tests/s3/versioning/test_s3_versioning.py` *(new)*

| Plan ID(s) | Status | Pytest | Evaluates |
|------------|--------|--------|-----------|
| Enable + list | built / skip-if-unsupported | `test_enable_versioning_and_list_versions` | Enable, two PUTs, ListObjectVersions (+ unique VersionIds) |
| Suspend | built / skip-if-unsupported | `test_suspend_versioning` | Suspend after enable; AccessDenied → skip |
| Delete marker / get-by-versionId | built / skip-if-unsupported | `test_versioning_delete_marker_and_get_by_version_id` | Delete marker + GET by VersionId |
| Versioned copy | built / skip-if-unsupported | `test_versioning_copy_object` | CopyObject under versioning |
| Suspend re-upload | built / skip-if-unsupported | `test_versioning_suspend_then_reupload` | Put after Suspend still readable |

### Lifecycle — `tests/s3/lifecycle/test_s3_lifecycle.py` *(new)*

| Plan ID(s) | Status | Pytest | Evaluates |
|------------|--------|--------|-----------|
| Lifecycle CRUD | built / skip-if-unsupported | `test_lifecycle_put_get_delete` | Put/Get/Delete lifecycle rule |
| Actual expire + notifications | pending | — | Needs wait / event target |

### Performance — `tests/s3/performance/test_s3_performance.py` *(new)*

| Plan ID(s) | Status | Pytest | Evaluates |
|------------|--------|--------|-----------|
| 4 KiB latency | built | `test_small_object_latency_probe` | PUT/GET p50 under soft ceiling |
| 1 MiB probe | built | `test_medium_object_throughput_probe` | 1 MiB put/get succeeds |
| Full perf matrix (16 MiB…1 GiB, ops/s) | pending | — | Dedicated runs |

### E2E — `tests/s3/e2e/test_s3_customer_scenarios.py`

| Plan ID(s) | Status | Pytest | Evaluates |
|------------|--------|--------|-----------|
| — | built | `test_e2e_app_object_store_happy_path` | Deploy account → put → hash → list → delete |
| — | built | `test_e2e_multi_account_isolation_smoke` | Primary tenant uses own bucket |

---

## Still pending (by plan area)

| Area | Plan IDs / topics | Next step |
|------|-------------------|-----------|
| Bucket CRUD | remaining create/delete edge cases | Expand beyond name validation |
| Object API extras | remaining edge cases | SSE headers, website, inventory (if ever exposed) |
| Lifecycle expire | actual expire wait | Async expire still pending (CRUD already built) |
| Load M×N | S3 load marker | Optional dedicated job (not every deploy) |
| Auth deep | S3-309,311 | Read-only account; revoke keys via `mms3` |
| Multiprotocol | S3-402–415, 421–454 | Expand POSIX; add NFS/SMB when protocol enabled |
| Concurrency stress | S3-511–514, C4–C6 | Higher workers / duration |
| CES HA | S3-601–610 | Controlled node/IP failure (marker `ha`) |
| TLS deep | Invalid/expired cert | Negative TLS suite |
| Lifecycle expire / notify | Event delivery | Async wait + notification target |
| Perf full | 100 MiB / 1 GiB / multipart perf | Separate job, not every deploy |

---

## Roadmap (take step by step)

| Phase | Focus | Marker hint | Status |
|-------|--------|-------------|--------|
| 1 | Sanity + integrity + basic auth + e2e + HTTP/HTTPS | `sanity or integrity or e2e or security` | **Done** |
| 2 | Multipart + auth/policy gaps | `multipart or auth` | **Built** (run on lab next) |
| 3 | Multiprotocol POSIX (+ later NFS/SMB) | `multiprotocol` | **Partial** (401/411 only) |
| 4 | CES HA | `ha` | **Pending** |
| 5 | Concurrency | `concurrency` | **Built** (lab-sized) |
| 6 | Versioning / lifecycle / perf | `versioning or lifecycle or performance` | **Built** (CRUD/probes; skip if unsupported) |

When a pending row is implemented, move it into the “Built now” tables and adjust Status.
