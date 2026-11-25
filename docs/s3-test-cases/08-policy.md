# Bucket policy / CORS / ACL / lock — S3-TC-080 … S3-TC-086

**Pytest:** `tests/s3/policy/test_s3_bucket_policy.py`
**Prerequisites:** [00-common-setup.md](00-common-setup.md).

**Critical:** Use object-IO Deny only (`GetObject`/`PutObject`/`DeleteObject`).
**Never** apply `Deny` on `s3:*` — that locks `DeleteBucketPolicy` on the shared lab bucket.

```bash
export KEY="policy-$(date +%s)-$$"

# Clear any stale policy first
s3api delete-bucket-policy --bucket "${S3_BUCKET}" 2>/dev/null || true

cat > /tmp/s3-deny-object-io.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [{
    "Sid": "ZypperDenyObjectIO",
    "Effect": "Deny",
    "Principal": "*",
    "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
    "Resource": ["arn:aws:s3:::${S3_BUCKET}/*"]
  }]
}
EOF
```

---

## S3-TC-080 — Policy put / get / delete

| Field | Value |
|-------|-------|
| **Objective** | Bucket policy CRUD |
| **Automated** | `test_bucket_policy_put_get_delete` |
| **Gated** | If PutBucketPolicy returns AccessDenied/NotImplemented → **SKIP** |

### Steps

```bash
s3api put-bucket-policy --bucket "${S3_BUCKET}" --policy file:///tmp/s3-deny-object-io.json
echo "put_exit=$?"

s3api get-bucket-policy --bucket "${S3_BUCKET}" --query Policy --output text | tee /tmp/s3-tc-080.policy
grep -E 'ZypperDenyObjectIO|"Deny"' /tmp/s3-tc-080.policy && echo "POLICY_OK"

s3api delete-bucket-policy --bucket "${S3_BUCKET}"
echo "del_exit=$?"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| put_exit | `0` **or** gated skip codes |
| POLICY_OK | printed when put succeeded |
| del_exit | `0` |

### Acceptance

Policy applied, readable, and removed. Admin APIs still usable afterward.

### Cleanup

```bash
s3api delete-bucket-policy --bucket "${S3_BUCKET}" 2>/dev/null || true
rm -f /tmp/s3-deny-object-io.json /tmp/s3-tc-080.policy
```

---

## S3-TC-081 — Deny blocks GetObject; delete restores

| Field | Value |
|-------|-------|
| **Objective** | Object Deny enforced then reversible |
| **Automated** | `test_bucket_policy_deny_blocks_then_allow_after_delete` |
| **Gated** | Skip if PutBucketPolicy unsupported |

### Steps

```bash
printf 'policy-probe' > /tmp/s3-tc-081.body
s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body /tmp/s3-tc-081.body

s3api put-bucket-policy --bucket "${S3_BUCKET}" --policy file:///tmp/s3-deny-object-io.json

# GET must FAIL under Deny
s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" /tmp/s3-tc-081.denied
echo "deny_get_exit=$?"

s3api delete-bucket-policy --bucket "${S3_BUCKET}"

s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" /tmp/s3-tc-081.got
cmp /tmp/s3-tc-081.body /tmp/s3-tc-081.got && echo "RESTORED_OK"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| deny_get_exit | **non-zero** (`AccessDenied`) |
| RESTORED_OK | printed after policy delete |

### Acceptance

Deny blocks GET; after DeleteBucketPolicy, GET returns `policy-probe`.

### Cleanup

```bash
s3api delete-bucket-policy --bucket "${S3_BUCKET}" 2>/dev/null || true
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}" 2>/dev/null || true
rm -f /tmp/s3-tc-081.body /tmp/s3-tc-081.denied /tmp/s3-tc-081.got /tmp/s3-deny-object-io.json
```

### Recovery if bucket was locked by Deny `s3:*`

If a prior run used Deny-all and even `delete-bucket-policy` fails:

1. Live pytest session fixture `ensure_s3_bucket_api_writable` probes PutObject and
   auto-recreates the shared `zypper-test` bucket via `mms3` when policy clear fails.
2. Prefer recreating the deploy bucket via `mms3 bucket delete` / `mms3 bucket create`
   (only if safe for the lab), **or**
3. Redeploy / re-run `ces_s3_setup` for the env, **or**
4. Ask Scale/NooBaa admin to clear the policy from the service side.

Then re-run S3-TC-080/081 with the **object-IO-only** policy above.

---

## S3-TC-082 — Invalid policy rejected

| **Automated** | `test_bucket_policy_invalid_document_rejected` |
| Put `{not-json` → must error; clear policy after.

## S3-TC-083 — Multi-statement deny put/get/delete

| **Automated** | `test_bucket_policy_multi_statement_round_trip` |
| Two object-IO Deny Sids stored and removable (never `s3:*`).

## S3-TC-084 — Bucket CORS CRUD

| **Automated** | `test_bucket_cors_put_get_delete` |
| Put/Get/Delete CORS; skip if unsupported.

## S3-TC-085 — ACL get smoke

| **Automated** | `test_bucket_and_object_acl_get_smoke` |
| GetBucketAcl + GetObjectAcl; skip if unsupported.

## S3-TC-086 — Object Lock config get smoke

| **Automated** | `test_object_lock_configuration_get_smoke` |
| GetObjectLockConfiguration; **expect SKIP** on most CES/NSFS builds.
