# Auth — S3-TC-040 … S3-TC-046

**Pytest:** `tests/s3/auth/test_s3_auth.py`, `test_s3_auth_extended.py`
**Prerequisites:** [00-common-setup.md](00-common-setup.md). Keep good keys in `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`.

```bash
export KEY="auth-$(date +%s)-$$"
GOOD_ACCESS="${AWS_ACCESS_KEY_ID}"
GOOD_SECRET="${AWS_SECRET_ACCESS_KEY}"
```

---

## S3-TC-040 — Valid credentials

| Field | Value |
|-------|-------|
| **Objective** | Deploy keys can PutObject and GetObject returns the same body |
| **Automated** | `test_valid_credentials` |

### Steps

```bash
printf 'ok' > /tmp/s3-tc-040.body
s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body /tmp/s3-tc-040.body
s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" /tmp/s3-tc-040.got
cmp /tmp/s3-tc-040.body /tmp/s3-tc-040.got
echo "exit=$?"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| exit | `0` |
| body | `cmp` matches `/tmp/s3-tc-040.body` |
| error | no `AccessDenied` / `InvalidAccessKeyId` |

### Acceptance

PUT succeeds and GET body matches what was put.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}" 2>/dev/null || true
rm -f /tmp/s3-tc-040.body /tmp/s3-tc-040.got
```

---

## S3-TC-041 — Invalid access key

| Field | Value |
|-------|-------|
| **Objective** | Wrong access key cannot ListBuckets |
| **Automated** | `test_invalid_access_key` |

### Steps

```bash
AWS_ACCESS_KEY_ID='INVALIDACCESSKEY000' \
AWS_SECRET_ACCESS_KEY="${GOOD_SECRET}" \
  aws --endpoint-url "${S3_ENDPOINT}" --no-verify-ssl s3api list-buckets
echo "exit=$?"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| exit | **non-zero** |
| error text | contains `InvalidAccessKeyId` / `AccessDenied` / `InvalidAccessKey` / similar auth failure |

### Acceptance

ListBuckets fails authentication (not a hang / empty success).

### Cleanup

```bash
export AWS_ACCESS_KEY_ID="${GOOD_ACCESS}"
export AWS_SECRET_ACCESS_KEY="${GOOD_SECRET}"
```

---

## S3-TC-042 — Invalid secret key

| Field | Value |
|-------|-------|
| **Objective** | Wrong secret cannot ListBuckets |
| **Automated** | `test_invalid_secret_key` |

### Steps

```bash
AWS_ACCESS_KEY_ID="${GOOD_ACCESS}" \
AWS_SECRET_ACCESS_KEY='INVALIDSECRETKEY000000000000000000000' \
  aws --endpoint-url "${S3_ENDPOINT}" --no-verify-ssl s3api list-buckets
echo "exit=$?"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| exit | non-zero |
| error | signature / auth failure (`SignatureDoesNotMatch` or equivalent) |

### Acceptance

Auth failure for bad secret.

### Cleanup

Restore good keys (same as S3-TC-041 cleanup).

---

## S3-TC-043 — Missing credentials

| Field | Value |
|-------|-------|
| **Objective** | Empty keys cannot ListBuckets |
| **Automated** | `test_missing_credentials` |

### Steps

```bash
AWS_ACCESS_KEY_ID='' AWS_SECRET_ACCESS_KEY='' \
  aws --endpoint-url "${S3_ENDPOINT}" --no-verify-ssl s3api list-buckets
echo "exit=$?"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| exit | non-zero |
| error | credentials / auth related |

### Acceptance

No successful anonymous list.

### Cleanup

Restore good keys.

---

## S3-TC-044 — Tampered signature

| Field | Value |
|-------|-------|
| **Objective** | Slightly corrupted secret fails SigV4 |
| **Automated** | `test_tampered_signature_rejected` |

### Steps

```bash
# Flip last character of the real secret
LAST=$(printf '%s' "${GOOD_SECRET}" | tail -c 1)
if [ "${LAST}" = "A" ]; then FLIP=B; else FLIP=A; fi
TAMPERED="$(printf '%s' "${GOOD_SECRET}" | sed 's/.$//')${FLIP}"

AWS_ACCESS_KEY_ID="${GOOD_ACCESS}" \
AWS_SECRET_ACCESS_KEY="${TAMPERED}" \
  aws --endpoint-url "${S3_ENDPOINT}" --no-verify-ssl s3api list-buckets
echo "exit=$?"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| exit | non-zero |
| error | signature mismatch / access denied |

### Acceptance

Tampered secret rejected.

### Cleanup

Restore good keys.

---

## S3-TC-045 — Foreign principal denied on primary bucket

| Field | Value |
|-------|-------|
| **Objective** | Non-owner / invalid principal cannot PutObject |
| **Automated** | `test_foreign_account_denied_on_primary_bucket` |

### Steps

```bash
printf 'nope' > /tmp/s3-tc-045.body
AWS_ACCESS_KEY_ID='FOREIGNACCESSKEY00' \
AWS_SECRET_ACCESS_KEY="${GOOD_SECRET}" \
  aws --endpoint-url "${S3_ENDPOINT}" --no-verify-ssl \
  s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body /tmp/s3-tc-045.body
echo "exit=$?"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| exit | non-zero |
| error | `InvalidAccessKeyId` / `AccessDenied` / auth failure |

### Acceptance

Write denied. (Deep multi-account isolation is S3-TC-052.)

### Cleanup

```bash
export AWS_ACCESS_KEY_ID="${GOOD_ACCESS}"
export AWS_SECRET_ACCESS_KEY="${GOOD_SECRET}"
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}" 2>/dev/null || true
rm -f /tmp/s3-tc-045.body
```

---

## S3-TC-046 — Authorized write still works

| Field | Value |
|-------|-------|
| **Objective** | Owner still writes after deny cases and GET returns the same body |
| **Automated** | `test_authorized_write_still_works` |

### Steps

```bash
printf 'ok-write' > /tmp/s3-tc-046.body
s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body /tmp/s3-tc-046.body
s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" /tmp/s3-tc-046.got
cmp /tmp/s3-tc-046.body /tmp/s3-tc-046.got
echo "exit=$?"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| exit | `0` |
| body | `cmp` matches `/tmp/s3-tc-046.body` |

### Acceptance

Deploy credentials still work after negative auth TCs, and GET body matches the put.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}" 2>/dev/null || true
rm -f /tmp/s3-tc-046.body /tmp/s3-tc-046.got
```
