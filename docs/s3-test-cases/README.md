# CES S3 test cases — manual execution manuals

This directory is the **complete, manually runnable** test-case documentation for
ceph-qe-zypper CES S3 live suites. Use it when you need exact commands, expected
output, and pass/fail checks without reading pytest source.

| Document | Contents |
|----------|----------|
| **[00-common-setup.md](00-common-setup.md)** | Lab deploy, env vars, `mms3` key fetch, AWS CLI aliases, FS ownership, cleanup rules |
| **[00b-scale-cluster-validation.md](00b-scale-cluster-validation.md)** | **Required** dual-plane checks: client S3 API **and** Scale (`mms3` / `mmces` / GPFS object hash + ownership) |
| [01-sanity.md](01-sanity.md) | S3-TC-001 … 009, 015 … 019, 023 … 025 |
| [02-integrity.md](02-integrity.md) | S3-TC-010 … 014, 026 |
| [03-e2e.md](03-e2e.md) | S3-TC-020 … 021 |
| [04-transport.md](04-transport.md) | S3-TC-030 … 031 |
| [05-auth.md](05-auth.md) | S3-TC-040 … 046 |
| [06-accounts.md](06-accounts.md) | S3-TC-050 … 053 |
| [07-accounts-admin.md](07-accounts-admin.md) | S3-TC-060 … 071 |
| [08-policy.md](08-policy.md) | S3-TC-080 … 086 |
| [09-multipart.md](09-multipart.md) | S3-TC-090 … 097 |
| [10-concurrency.md](10-concurrency.md) | S3-TC-100 … 104 |
| [11-versioning.md](11-versioning.md) | S3-TC-110 … 114 |
| [12-lifecycle.md](12-lifecycle.md) | S3-TC-120 |
| [13-performance.md](13-performance.md) | S3-TC-130 … 131 |
| [14-multiprotocol.md](14-multiprotocol.md) | S3-TC-140 … 141 |

### Related (not manuals)

| Doc | Role |
|-----|------|
| [../s3-test-coverage.md](../s3-test-coverage.md) | Plan-ID ↔ pytest status |
| [../s3-ces-s3-inventory.md](../s3-ces-s3-inventory.md) | External `ces_s3` → zypper mapping |
| Automated run | `ceph-zypper run-tests … -m s3` (see common setup) |

### Dual-plane rule (do not skip)

CES S3 sits on IBM Storage Scale. **Client `aws s3api` alone is incomplete.**

1. **Client plane** — CES endpoint (put/get/list/auth).
2. **Scale plane** — `mms3` / `mmces` on the admin node, plus object files under `${S3_BUCKET_FS_PATH}` (hash + uid/gid).

See [00b-scale-cluster-validation.md](00b-scale-cluster-validation.md). Object TCs must show **CLIENT_SCALE_HASH_MATCH** (and gone-on-delete) in addition to API asserts.

### How to use a TC manually

1. Complete [00-common-setup.md](00-common-setup.md) once per lab session.
2. Run the baseline in [00b-scale-cluster-validation.md](00b-scale-cluster-validation.md) (§2 service + account + bucket).
3. Open the suite file for the TC ID.
4. Follow **Steps** (client **and** Scale sections).
5. Check **Expected result / Validation** on **both** planes.
6. Judge **Acceptance criteria** (dual-plane).
7. Always run **Cleanup**.

### TC index (quick)

| TC ID | Suite file | Title |
|-------|------------|-------|
| S3-TC-001 | [01-sanity](01-sanity.md) | List buckets |
| S3-TC-002 | [01-sanity](01-sanity.md) | Head deploy bucket |
| S3-TC-003 | [01-sanity](01-sanity.md) | Put/get/head/list/delete |
| S3-TC-004 | [01-sanity](01-sanity.md) | Copy object |
| S3-TC-005 | [01-sanity](01-sanity.md) | Multi-object delete |
| S3-TC-006 | [01-sanity](01-sanity.md) | Checksum round-trip |
| S3-TC-007 | [01-sanity](01-sanity.md) | GetObject byte range |
| S3-TC-008 | [01-sanity](01-sanity.md) | ListObjects prefix/delimiter |
| S3-TC-009 | [01-sanity](01-sanity.md) | Bucket name validation |
| S3-TC-015 | [01-sanity](01-sanity.md) | Object key name validation |
| S3-TC-016 | [01-sanity](01-sanity.md) | Conditional DeleteObject IfMatch |
| S3-TC-017 | [01-sanity](01-sanity.md) | User metadata |
| S3-TC-018 | [01-sanity](01-sanity.md) | Content-Type |
| S3-TC-019 | [01-sanity](01-sanity.md) | Object tagging |
| S3-TC-023 | [01-sanity](01-sanity.md) | Missing Get/Head |
| S3-TC-024 | [01-sanity](01-sanity.md) | Multiple object sizes |
| S3-TC-025 | [01-sanity](01-sanity.md) | List MaxKeys |
| S3-TC-010…014, 026 | [02-integrity](02-integrity.md) | Integrity |
| S3-TC-020…021 | [03-e2e](03-e2e.md) | E2E |
| S3-TC-030…031 | [04-transport](04-transport.md) | HTTP/HTTPS |
| S3-TC-040…046 | [05-auth](05-auth.md) | Auth |
| S3-TC-050…053 | [06-accounts](06-accounts.md) | Accounts |
| S3-TC-060…071 | [07-accounts-admin](07-accounts-admin.md) | Account admin |
| S3-TC-080…081 | [08-policy](08-policy.md) | Bucket policy |
| S3-TC-090…096 | [09-multipart](09-multipart.md) | Multipart |
| S3-TC-100…104 | [10-concurrency](10-concurrency.md) | Concurrency |
| S3-TC-110…111 | [11-versioning](11-versioning.md) | Versioning |
| S3-TC-120 | [12-lifecycle](12-lifecycle.md) | Lifecycle |
| S3-TC-130…131 | [13-performance](13-performance.md) | Performance |
| S3-TC-140…141 | [14-multiprotocol](14-multiprotocol.md) | S3↔POSIX |
