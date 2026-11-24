# Versioning — S3-TC-110 … S3-TC-114

**Pytest:** `tests/s3/versioning/test_s3_versioning.py`
**Prerequisites:** [00-common-setup.md](00-common-setup.md).
**Gated:** If `put-bucket-versioning` returns `AccessDenied` / `NotImplemented` → **SKIP** (not FAIL). CES/NooBaa builds often deny this API.

```bash
export KEY="ver-$(date +%s)-$$"
```

---

## S3-TC-110 — Enable versioning, two PUTs, list versions

| Field | Value |
|-------|-------|
| **Automated** | `test_enable_versioning_and_list_versions` |

### Steps

```bash
s3api put-bucket-versioning --bucket "${S3_BUCKET}" \
  --versioning-configuration Status=Enabled
echo "enable_exit=$?"
# If non-zero with AccessDenied/NotImplemented → STOP and mark SKIP

s3api get-bucket-versioning --bucket "${S3_BUCKET}"
# Expect Status: Enabled

printf 'v1' > /tmp/s3-tc-110.v1
printf 'v2' > /tmp/s3-tc-110.v2
s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body /tmp/s3-tc-110.v1
s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body /tmp/s3-tc-110.v2

s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" /tmp/s3-tc-110.cur
cmp /tmp/s3-tc-110.v2 /tmp/s3-tc-110.cur && echo "CURRENT_V2_OK"

s3api list-object-versions --bucket "${S3_BUCKET}" --prefix "${KEY}" \
  --query "length(Versions)" --output text | tee /tmp/s3-tc-110.nver
# Expect >= 2
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| enable | Status Enabled **or** SKIP |
| CURRENT_V2_OK | printed |
| versions count | ≥ 2 |

### Acceptance

When supported: current object is v2 and ≥2 versions listed.
When unsupported: record **SKIP**.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}" 2>/dev/null || true
# Optional: delete specific VersionIds if listed
s3api put-bucket-versioning --bucket "${S3_BUCKET}" \
  --versioning-configuration Status=Suspended 2>/dev/null || true
rm -f /tmp/s3-tc-110.*
```

---

## S3-TC-111 — Suspend versioning

| Field | Value |
|-------|-------|
| **Automated** | `test_suspend_versioning` |

### Steps

```bash
s3api put-bucket-versioning --bucket "${S3_BUCKET}" \
  --versioning-configuration Status=Enabled
echo "enable_exit=$?"
# SKIP entire TC if enable fails as unsupported

s3api put-bucket-versioning --bucket "${S3_BUCKET}" \
  --versioning-configuration Status=Suspended
s3api get-bucket-versioning --bucket "${S3_BUCKET}"
# Expect Status: Suspended
```

### Expected result / Validation

`get-bucket-versioning` shows `Suspended` (case-insensitive).

### Acceptance

Enabled → Suspended works when API available; otherwise **SKIP**.

### Cleanup

Leave Suspended (safe default) or restore prior state if your lab requires Enabled.

---

## S3-TC-112 — Delete marker + get by VersionId

| Field | Value |
|-------|-------|
| **Automated** | `test_versioning_delete_marker_and_get_by_version_id` |
| **Gated** | Skip if PutBucketVersioning unsupported |

### Steps

Enable versioning → put v1/v2 → `delete-object` (no VersionId) → current GET fails → `get-object --version-id <latest>` returns v2 → list shows DeleteMarkers.

### Acceptance

Delete marker hides current; VersionId GET still works when versioning is supported.

---

## S3-TC-113 — Versioned CopyObject

| Field | Value |
|-------|-------|
| **Automated** | `test_versioning_copy_object` |

### Steps

Enable → put source → `copy-object` → GET dest matches.

### Acceptance

Dest body equals source when versioning APIs work.

---

## S3-TC-114 — Suspend then re-upload

| Field | Value |
|-------|-------|
| **Automated** | `test_versioning_suspend_then_reupload` |

### Steps

Enable → put → Suspend → put new body → GET == new body.

### Acceptance

Current object readable after suspend+overwrite.
