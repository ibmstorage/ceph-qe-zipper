# Lifecycle — S3-TC-120

**Pytest:** `tests/s3/lifecycle/test_s3_lifecycle.py`
**Prerequisites:** [00-common-setup.md](00-common-setup.md).
**Gated:** Skip if PutBucketLifecycleConfiguration unsupported.
**Out of scope:** Waiting for actual object expiry / notifications.

---

## S3-TC-120 — Lifecycle rule put / get / delete

| Field | Value |
|-------|-------|
| **Automated** | `test_lifecycle_put_get_delete` |

### Steps

```bash
cat > /tmp/s3-tc-120.rules.json <<'EOF'
{
  "Rules": [
    {
      "ID": "zypper-expire-prefix",
      "Filter": { "Prefix": "zypper-lc/" },
      "Status": "Enabled",
      "Expiration": { "Days": 1 }
    }
  ]
}
EOF

s3api put-bucket-lifecycle-configuration --bucket "${S3_BUCKET}" \
  --lifecycle-configuration file:///tmp/s3-tc-120.rules.json
echo "put_exit=$?"
# AccessDenied/NotImplemented → SKIP

s3api get-bucket-lifecycle-configuration --bucket "${S3_BUCKET}" \
  --query "Rules[].ID" --output text | tee /tmp/s3-tc-120.ids
grep -F "zypper-expire-prefix" /tmp/s3-tc-120.ids && echo "RULE_OK"

s3api delete-bucket-lifecycle --bucket "${S3_BUCKET}"
echo "del_exit=$?"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| put_exit | `0` or gated SKIP |
| RULE_OK | printed when put succeeded |
| del_exit | `0` |

### Acceptance

Rule ID present on get; lifecycle deleted afterward. **Do not** wait Days=1 for expiry.

### Cleanup

```bash
s3api delete-bucket-lifecycle --bucket "${S3_BUCKET}" 2>/dev/null || true
rm -f /tmp/s3-tc-120.rules.json /tmp/s3-tc-120.ids
```
