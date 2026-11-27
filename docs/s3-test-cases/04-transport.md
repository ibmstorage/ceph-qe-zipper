# Transport — S3-TC-030 … S3-TC-031

**Pytest:** `tests/s3/security/test_s3_transport.py`
**Prerequisites:** [00-common-setup.md](00-common-setup.md).

```bash
export KEY="xfer-$(date +%s)-$$"
```

---

## S3-TC-030 — HTTP put/get

| Field | Value |
|-------|-------|
| **Objective** | Object IO over HTTP `:6001` when `ALLOW_HTTP=true` |
| **Automated** | `test_http_put_get` |

### Prerequisites (extra)

```bash
ssh_admin "/usr/lpp/mmfs/bin/mms3 config list" | grep -i ALLOW_HTTP
```

If `ALLOW_HTTP : false`, either enable it or **SKIP** this TC:

```bash
# Optional (lab only) — matches deploy setup behavior (--force skips [y|n] restart prompt)
ssh_admin "/usr/lpp/mmfs/bin/mms3 config change ALLOW_HTTP=true --force"
```

### Steps

```bash
export S3_ENDPOINT="${S3_HTTP_ENDPOINT}"   # http://<ces>:6001
printf 'http-transport-%s' "${KEY}" > /tmp/s3-tc-030.body
EXP=$(sha256sum /tmp/s3-tc-030.body | awk '{print $1}')
OBJ="${KEY}-http"

s3api put-object --bucket "${S3_BUCKET}" --key "${OBJ}" --body /tmp/s3-tc-030.body
s3api get-object --bucket "${S3_BUCKET}" --key "${OBJ}" /tmp/s3-tc-030.got
GOT=$(sha256sum /tmp/s3-tc-030.got | awk '{print $1}')
test "${EXP}" = "${GOT}" && echo "HTTP_OK"
echo "endpoint=${S3_ENDPOINT}"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| endpoint | starts with `http://` |
| put/get | exit `0` |
| HTTP_OK | printed |

### Acceptance

HTTP round-trip with matching SHA-256.
**SKIP** (not FAIL) if ALLOW_HTTP cannot be enabled on this build.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}-http" 2>/dev/null || true
rm -f /tmp/s3-tc-030.body /tmp/s3-tc-030.got
export S3_ENDPOINT="${S3_HTTP_ENDPOINT}"
```

---

## S3-TC-031 — HTTPS put/get

| Field | Value |
|-------|-------|
| **Objective** | Object IO over HTTPS `:6443` (lab: SSL verify off) |
| **Automated** | `test_https_put_get` |

### Steps

```bash
export S3_ENDPOINT="${S3_HTTPS_ENDPOINT}"  # https://<ces>:6443
# aws_s3 already uses --no-verify-ssl

printf 'https-transport-%s' "${KEY}" > /tmp/s3-tc-031.body
EXP=$(sha256sum /tmp/s3-tc-031.body | awk '{print $1}')
OBJ="${KEY}-https"

s3api put-object --bucket "${S3_BUCKET}" --key "${OBJ}" --body /tmp/s3-tc-031.body
s3api get-object --bucket "${S3_BUCKET}" --key "${OBJ}" /tmp/s3-tc-031.got
GOT=$(sha256sum /tmp/s3-tc-031.got | awk '{print $1}')
test "${EXP}" = "${GOT}" && echo "HTTPS_OK"
echo "endpoint=${S3_ENDPOINT}"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| endpoint | starts with `https://` |
| put/get | exit `0` (TLS handshake OK with verify disabled) |
| HTTPS_OK | printed |

### Acceptance

HTTPS round-trip with matching SHA-256.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}-https" 2>/dev/null || true
rm -f /tmp/s3-tc-031.body /tmp/s3-tc-031.got
export S3_ENDPOINT="${S3_HTTP_ENDPOINT}"   # restore default
```
