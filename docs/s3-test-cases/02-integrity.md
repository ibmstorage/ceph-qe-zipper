# Integrity — S3-TC-010 … S3-TC-014, S3-TC-026

**Pytest:** `tests/s3/integrity/test_s3_integrity.py`
**Prerequisites:** [00-common-setup.md](00-common-setup.md) + [00b-scale-cluster-validation.md](00b-scale-cluster-validation.md).

After every PUT, run the dual-plane check:

```bash
# EXP = sha256 of local body used in put-object
SCALE_HASH=$(scale_sha256_object "${KEY}" | awk '{print $1}')
test "${EXP}" = "${SCALE_HASH}" && echo "CLIENT_SCALE_HASH_MATCH"
scale_stat_object "${KEY}"   # uid/gid must be ${S3_UID}:${S3_GID}
```

After DELETE, confirm `scale_find_object` returns empty (`SCALE_OBJECT_GONE_OK`).

```bash
export KEY="integ-$(date +%s)-$$"
```

---

## S3-TC-010 — Zero-byte object

| Field | Value |
|-------|-------|
| **Objective** | Empty object put/get |
| **Automated** | `test_zero_byte_object` |

### Steps

```bash
: > /tmp/s3-tc-010.empty
s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body /tmp/s3-tc-010.empty
s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" /tmp/s3-tc-010.got
wc -c /tmp/s3-tc-010.got
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| put/get exit | `0` |
| `wc -c` | `0 /tmp/s3-tc-010.got` |

### Acceptance

Retrieved object is exactly empty.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}" 2>/dev/null || true
rm -f /tmp/s3-tc-010.empty /tmp/s3-tc-010.got
```

---

## S3-TC-011 — Binary integrity (64 KiB)

| Field | Value |
|-------|-------|
| **Objective** | Random binary survives put/get |
| **Automated** | `test_binary_integrity` |

### Steps

```bash
dd if=/dev/urandom of=/tmp/s3-tc-011.body bs=1024 count=64 status=none
EXP=$(sha256sum /tmp/s3-tc-011.body | awk '{print $1}')
s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body /tmp/s3-tc-011.body
s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" /tmp/s3-tc-011.got
GOT=$(sha256sum /tmp/s3-tc-011.got | awk '{print $1}')
test "${EXP}" = "${GOT}" && echo "HASH_OK"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| size | both files 65536 bytes |
| HASH_OK | printed |

### Acceptance

SHA-256 digests match.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}" 2>/dev/null || true
rm -f /tmp/s3-tc-011.body /tmp/s3-tc-011.got
```

---

## S3-TC-012 — Large object (~8 MiB)

| Field | Value |
|-------|-------|
| **Objective** | 8 MiB single-PUT integrity |
| **Automated** | `test_large_object` |
| **Prerequisites** | Enough free space on Scale FS |

### Steps

```bash
dd if=/dev/urandom of=/tmp/s3-tc-012.body bs=1M count=8 status=none
EXP=$(sha256sum /tmp/s3-tc-012.body | awk '{print $1}')
s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body /tmp/s3-tc-012.body
s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" /tmp/s3-tc-012.got
GOT=$(sha256sum /tmp/s3-tc-012.got | awk '{print $1}')
test "${EXP}" = "${GOT}" && echo "HASH_OK"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| put/get | exit `0` (may take longer than small objects) |
| HASH_OK | printed |

### Acceptance

SHA-256 digests match for 8 MiB payload.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}" 2>/dev/null || true
rm -f /tmp/s3-tc-012.body /tmp/s3-tc-012.got
```

---

## S3-TC-013 — Overwrite object

| Field | Value |
|-------|-------|
| **Objective** | Second PUT replaces content |
| **Automated** | `test_overwrite_object` |

### Steps

```bash
printf 'first' > /tmp/s3-tc-013.a
printf 'second-content' > /tmp/s3-tc-013.b
s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body /tmp/s3-tc-013.a
s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body /tmp/s3-tc-013.b
s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" /tmp/s3-tc-013.got
cmp /tmp/s3-tc-013.b /tmp/s3-tc-013.got && echo "OVERWRITE_OK"
sha256sum /tmp/s3-tc-013.b /tmp/s3-tc-013.got
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| OVERWRITE_OK | printed |
| digests | both lines show the same hash |
| not first | file content is `second-content`, not `first` |

### Acceptance

Latest writer wins; digests match second body.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}" 2>/dev/null || true
rm -f /tmp/s3-tc-013.a /tmp/s3-tc-013.b /tmp/s3-tc-013.got
```

---

## S3-TC-014 — PutObject ChecksumAlgorithm=SHA256

| **Automated** | `test_put_with_checksum_algorithm_sha256` |
| Put with checksum algorithm → GET body matches; skip if unsupported.

## S3-TC-026 — UTF-8 body + CopyObject overwrite

| **Automated** | `test_unicode_body_and_copy_overwrite` |
| Unicode PUT/GET; copy onto existing dest replaces old bytes.
