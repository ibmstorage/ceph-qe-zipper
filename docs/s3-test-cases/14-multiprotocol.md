# Multiprotocol (S3 ↔ POSIX) — S3-TC-140 … S3-TC-141

**Pytest:** `tests/s3/multiprotocol/test_s3_posix.py`
**Prerequisites:** [00-common-setup.md](00-common-setup.md) **plus**:

| Extra | Requirement |
|-------|-------------|
| GPFS client | VSI with `access: gpfs` in the context; Scale client joined |
| Mount | POSIX mount of `${FS_MOUNT}` on the GPFS client |
| Path | `${S3_BUCKET_FS_PATH}` visible on the client (same Scale FS) |
| SSH | Reachable `GPFS_CLIENT_IP` as root |

```bash
export GPFS_CLIENT_IP=<gpfs-client-private-ip>
export KEY="posix-$(date +%s)-$$"
ssh_gpfs() { ssh -o StrictHostKeyChecking=no "root@${GPFS_CLIENT_IP}" "$@"; }
```

Verify mount:

```bash
ssh_gpfs "df -h ${FS_MOUNT}; ls -ld ${S3_BUCKET_FS_PATH}"
```

**Expected:** mount present; bucket path exists and is accessible.

---

## S3-TC-140 — S3 PUT visible on POSIX

| Field | Value |
|-------|-------|
| **Automated** | `test_s3_to_posix` |
| **Plan** | S3-401 |

### Steps

```bash
printf 's3-to-posix-payload' > /tmp/s3-tc-140.body
EXP=$(sha256sum /tmp/s3-tc-140.body | awk '{print $1}')
s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body /tmp/s3-tc-140.body

REMOTE="${S3_BUCKET_FS_PATH}/${KEY}"
# Try direct path first
ssh_gpfs "test -f $(printf %q "${REMOTE}") && sha256sum $(printf %q "${REMOTE}")" \
  | tee /tmp/s3-tc-140.sha \
  || ssh_gpfs "f=\$(find $(printf %q "${S3_BUCKET_FS_PATH}") -type f -name $(printf %q "$(basename "${KEY}")") | head -1); test -n \"\$f\" && sha256sum \"\$f\"" \
  | tee /tmp/s3-tc-140.sha

grep -F "${EXP}" /tmp/s3-tc-140.sha && echo "POSIX_HASH_OK"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| put-object | exit `0` |
| POSIX_HASH_OK | remote sha256 contains expected digest |

### Acceptance

Object written via S3 is present on GPFS with matching content hash.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}" 2>/dev/null || true
ssh_gpfs "rm -f $(printf %q "${S3_BUCKET_FS_PATH}/${KEY}")" 2>/dev/null || true
rm -f /tmp/s3-tc-140.body /tmp/s3-tc-140.sha
```

---

## S3-TC-141 — POSIX write readable via S3 GET

| Field | Value |
|-------|-------|
| **Automated** | `test_posix_to_s3` |
| **Plan** | S3-411 |

### Steps

```bash
# Use a flat key (basename) under the bucket FS path — matches NSFS layout used by the automated test
FLAT_KEY=$(basename "${KEY}")
REMOTE="${S3_BUCKET_FS_PATH}/${FLAT_KEY}"
BODY='posix-to-s3-payload'

ssh_gpfs "printf '%s' $(printf %q "${BODY}") > $(printf %q "${REMOTE}") && sync && test -s $(printf %q "${REMOTE}")"

s3api get-object --bucket "${S3_BUCKET}" --key "${FLAT_KEY}" /tmp/s3-tc-141.got
printf '%s' "${BODY}" > /tmp/s3-tc-141.expect
cmp /tmp/s3-tc-141.expect /tmp/s3-tc-141.got && echo "S3_GET_OK"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| remote write | `test -s` succeeds on GPFS |
| S3_GET_OK | printed |

### Acceptance

File created on POSIX under the bucket directory is returned by S3 GET with identical bytes.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${FLAT_KEY}" 2>/dev/null || true
ssh_gpfs "rm -f $(printf %q "${S3_BUCKET_FS_PATH}/${FLAT_KEY}")" 2>/dev/null || true
rm -f /tmp/s3-tc-141.expect /tmp/s3-tc-141.got
```
