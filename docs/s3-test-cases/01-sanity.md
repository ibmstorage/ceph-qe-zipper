# Sanity — S3-TC-001 … S3-TC-009, S3-TC-015 … S3-TC-019, S3-TC-023 … S3-TC-025

**Pytest:** `tests/s3/sanity/test_s3_io.py`
**Prerequisites:** [00-common-setup.md](00-common-setup.md) + [00b-scale-cluster-validation.md](00b-scale-cluster-validation.md) helpers loaded.
**Source note:** Extra IO TCs (metadata, Content-Type, tagging, sizes, MaxKeys, missing key) plus RGW-inspired range/listing/naming.

```bash
export KEY="sanity-$(date +%s)-$$"
```

---

## S3-TC-001 — Endpoint lists buckets

| Field | Value |
|-------|-------|
| **Objective** | Authenticated `ListBuckets` succeeds **and** matches Scale `mms3 bucket list` |
| **Automated** | `test_endpoint_lists_buckets` |

### Steps — client plane

```bash
s3api list-buckets --query "Buckets[].Name" --output text | tee /tmp/s3-tc-001.client
echo "exit=$?"
```

### Steps — Scale plane

```bash
mms3 bucket list | tee /tmp/s3-tc-001.scale
ssh_admin "/usr/lpp/mmfs/bin/mmces service list" 2>/dev/null | tee /tmp/s3-tc-001.ces || true
```

### Expected result / Validation

| Plane | Check | Pass if |
|-------|-------|---------|
| Client | exit | `0`; names printed (may include `zypper-test`) |
| Client | auth | no `InvalidAccessKeyId` / signature errors |
| Scale | `mms3 bucket list` | exit `0`; includes deploy bucket if client lists it |
| Compare | `${S3_BUCKET}` | present in **both** client list and `mms3 bucket list` (or both agree it is absent on a fresh empty system) |
| Scale | CES | S3 service enabled/running on protocol nodes |

### Acceptance

Client ListBuckets works **and** Scale inventory agrees on the deploy bucket name.

### Cleanup

None.

---

## S3-TC-002 — Head deploy bucket

| Field | Value |
|-------|-------|
| **Objective** | Deploy bucket headable on CES **and** present as Scale FS dir + `mms3` bucket |
| **Automated** | `test_head_default_bucket` |

### Steps — client plane

```bash
s3api head-bucket --bucket "${S3_BUCKET}"; echo "head_exit=$?"
s3api list-buckets --query "Buckets[].Name" --output text
```

### Steps — Scale plane

```bash
mms3 bucket list "${S3_BUCKET}"
ssh_admin "ls -ld ${S3_BUCKET_FS_PATH}"
ssh_admin "stat -c 'uid=%u gid=%g mode=%a' ${S3_BUCKET_FS_PATH}"
```

### Expected result / Validation

| Plane | Check | Pass if |
|-------|-------|---------|
| Client | head-bucket | exit `0` |
| Client | list-buckets | contains `${S3_BUCKET}` |
| Scale | `mms3 bucket list` | shows `${S3_BUCKET}` |
| Scale | FS path | directory exists |
| Scale | ownership | uid/gid == `${S3_UID}` / `${S3_GID}` |

### Acceptance

Client head + Scale `mms3` + FS directory/ownership all agree.

### Cleanup

None.

---

## S3-TC-003 — Put / get / head / list / delete

| Field | Value |
|-------|-------|
| **Objective** | Full object CRUD with **client ↔ Scale FS hash** comparison |
| **Automated** | `test_put_get_head_list_delete` |

### Steps — client plane

1. Create a local payload and PUT:

```bash
BODY="zypper-s3-sanity-${KEY}"
printf '%s' "${BODY}" > "/tmp/${KEY}.body"
EXP=$(sha256sum "/tmp/${KEY}.body" | awk '{print $1}')
s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body "/tmp/${KEY}.body"
```

2. GET and compare:

```bash
s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" "/tmp/${KEY}.got"
cmp "/tmp/${KEY}.body" "/tmp/${KEY}.got" && echo "GET_OK"
```

3. HEAD and check size:

```bash
s3api head-object --bucket "${S3_BUCKET}" --key "${KEY}"
# ContentLength must equal $(wc -c < "/tmp/${KEY}.body")
```

4. LIST contains key:

```bash
s3api list-objects-v2 --bucket "${S3_BUCKET}" --prefix "${KEY}" \
  --query "Contents[].Key" --output text
```

### Steps — Scale plane (after PUT, before DELETE)

```bash
# Helpers from 00b-scale-cluster-validation.md
scale_stat_object "${KEY}"
SCALE_HASH=$(scale_sha256_object "${KEY}" | awk '{print $1}')
echo "client_sha256=${EXP}"
echo "scale_sha256=${SCALE_HASH}"
test "${EXP}" = "${SCALE_HASH}" && echo "CLIENT_SCALE_HASH_MATCH"
```

### Steps — delete on both planes

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}"
s3api list-objects-v2 --bucket "${S3_BUCKET}" --prefix "${KEY}" \
  --query "length(Contents||\`[]\`)" --output text

path=$(scale_find_object "${KEY}" || true)
test -z "${path}" && echo "SCALE_OBJECT_GONE_OK" || echo "SCALE_STILL_PRESENT=${path}"
```

### Expected result / Validation

| Plane | Check | Pass if |
|-------|-------|---------|
| Client | PUT / GET / HEAD / LIST | GET_OK; ContentLength matches; key listed |
| Scale | FS object | exists under bucket path after PUT |
| Compare | hash | `CLIENT_SCALE_HASH_MATCH` |
| Scale | ownership | uid/gid == `${S3_UID}:${S3_GID}` |
| Client | LIST after delete | `0` |
| Scale | after delete | `SCALE_OBJECT_GONE_OK` |

### Acceptance

Dual-plane: client CRUD **and** Scale FS hash/ownership match; object gone on Scale after delete.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}" 2>/dev/null || true
rm -f "/tmp/${KEY}.body" "/tmp/${KEY}.got"
```

---

## S3-TC-004 — Copy object

| Field | Value |
|-------|-------|
| **Objective** | `CopyObject` preserves bytes on client **and** Scale FS for dest key |
| **Automated** | `test_copy_object` |

### Steps — client

```bash
SRC="${KEY}-src"
DST="${KEY}-copy"
printf 'copy-source' > "/tmp/${SRC}.body"
EXP=$(sha256sum "/tmp/${SRC}.body" | awk '{print $1}')
s3api put-object --bucket "${S3_BUCKET}" --key "${SRC}" --body "/tmp/${SRC}.body"
s3api copy-object --bucket "${S3_BUCKET}" --key "${DST}" \
  --copy-source "${S3_BUCKET}/${SRC}"
s3api get-object --bucket "${S3_BUCKET}" --key "${DST}" "/tmp/${DST}.got"
cmp "/tmp/${SRC}.body" "/tmp/${DST}.got" && echo "COPY_OK"
```

### Steps — Scale

```bash
SCALE_HASH=$(scale_sha256_object "${DST}" | awk '{print $1}')
test "${EXP}" = "${SCALE_HASH}" && echo "CLIENT_SCALE_HASH_MATCH_DST"
scale_stat_object "${DST}"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| COPY_OK | client dest == source |
| CLIENT_SCALE_HASH_MATCH_DST | Scale file for dest == same hash |

### Acceptance

Client copy OK **and** Scale FS holds matching dest bytes.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${SRC}" 2>/dev/null || true
s3api delete-object --bucket "${S3_BUCKET}" --key "${DST}" 2>/dev/null || true
rm -f "/tmp/${SRC}.body" "/tmp/${DST}.got"
```

---

## S3-TC-005 — Multi-object delete

| Field | Value |
|-------|-------|
| **Objective** | `DeleteObjects` clears multiple keys |
| **Automated** | `test_multi_object_delete` |

### Steps

```bash
for i in 0 1 2; do
  printf 'x' > "/tmp/${KEY}-${i}.body"
  s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}-${i}" --body "/tmp/${KEY}-${i}.body"
done

cat > "/tmp/${KEY}-delete.json" <<EOF
{"Objects":[{"Key":"${KEY}-0"},{"Key":"${KEY}-1"},{"Key":"${KEY}-2"}],"Quiet":true}
EOF

s3api delete-objects --bucket "${S3_BUCKET}" --delete "file:///tmp/${KEY}-delete.json"

s3api list-objects-v2 --bucket "${S3_BUCKET}" --prefix "${KEY}" \
  --query "length(Contents||\`[]\`)" --output text
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| delete-objects | exit `0` |
| list count | `0` |

### Acceptance

No keys remain under the prefix.

### Cleanup

```bash
s3api delete-objects --bucket "${S3_BUCKET}" --delete "file:///tmp/${KEY}-delete.json" 2>/dev/null || true
rm -f /tmp/${KEY}-*.body "/tmp/${KEY}-delete.json"
```

---

## S3-TC-006 — Checksum round-trip

| Field | Value |
|-------|-------|
| **Objective** | SHA-256 survives put/get **and** matches Scale FS file |
| **Automated** | `test_checksum_round_trip` |

### Steps — client

```bash
python3 - <<'PY'
from pathlib import Path
Path("/tmp/s3-tc-006.body").write_bytes(bytes(range(256)) * 4)
PY

EXPECTED=$(sha256sum /tmp/s3-tc-006.body | awk '{print $1}')
s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body /tmp/s3-tc-006.body
s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" /tmp/s3-tc-006.got
GOT=$(sha256sum /tmp/s3-tc-006.got | awk '{print $1}')
test "${EXPECTED}" = "${GOT}" && echo "CLIENT_HASH_OK"
```

### Steps — Scale

```bash
SCALE_HASH=$(scale_sha256_object "${KEY}" | awk '{print $1}')
test "${EXPECTED}" = "${SCALE_HASH}" && echo "CLIENT_SCALE_HASH_MATCH"
scale_stat_object "${KEY}"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| CLIENT_HASH_OK | client get == put |
| CLIENT_SCALE_HASH_MATCH | Scale file == put |
| ownership | uid/gid == account |

### Acceptance

`sha256(put) == sha256(client get) == sha256(Scale FS)`.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}" 2>/dev/null || true
# Confirm Scale gone
path=$(scale_find_object "${KEY}" || true); test -z "${path}" && echo "SCALE_OBJECT_GONE_OK"
rm -f /tmp/s3-tc-006.body /tmp/s3-tc-006.got
```

---

## S3-TC-007 — GetObject byte range

| Field | Value |
|-------|-------|
| **Objective** | `Range` on GetObject returns the requested slice; out-of-range fails |
| **Automated** | `test_get_object_byte_range` |

### Steps — client

```bash
python3 -c 'open("/tmp/s3-tc-007.body","wb").write(b"0123456789abcdef")'
s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body /tmp/s3-tc-007.body
s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" --range bytes=0-3 /tmp/s3-tc-007.r0
s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" --range bytes=4-9 /tmp/s3-tc-007.r1
test "$(cat /tmp/s3-tc-007.r0)" = "0123" && echo "RANGE_HEAD_OK"
test "$(cat /tmp/s3-tc-007.r1)" = "456789" && echo "RANGE_MID_OK"
s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" --range bytes=100-200 /tmp/out 2>&1 | tee /tmp/s3-tc-007.bad
echo "bad_exit=$?"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| RANGE_HEAD_OK / RANGE_MID_OK | printed |
| bad_exit | non-zero (`InvalidRange` / similar) |

### Acceptance

Valid ranges match slices; invalid range errors. Skip only if Range is NotImplemented.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}" 2>/dev/null || true
rm -f /tmp/s3-tc-007.*
```

---

## S3-TC-008 — ListObjects prefix and delimiter

| Field | Value |
|-------|-------|
| **Objective** | Prefix filters keys; delimiter returns CommonPrefixes |
| **Automated** | `test_list_objects_prefix_and_delimiter` |

### Steps — client

```bash
PREF="${KEY}/"
s3api put-object --bucket "${S3_BUCKET}" --key "${PREF}root.txt" --body <(echo root)
s3api put-object --bucket "${S3_BUCKET}" --key "${PREF}dir-a/one.txt" --body <(echo a1)
s3api put-object --bucket "${S3_BUCKET}" --key "${PREF}dir-a/two.txt" --body <(echo a2)
s3api put-object --bucket "${S3_BUCKET}" --key "${PREF}dir-b/x.txt" --body <(echo b)
s3api list-objects-v2 --bucket "${S3_BUCKET}" --prefix "${PREF}" --query "Contents[].Key" --output text
s3api list-objects-v2 --bucket "${S3_BUCKET}" --prefix "${PREF}" --delimiter / \
  --query "[Contents[].Key,CommonPrefixes[].Prefix]" --output text
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| prefix list | four keys under `${PREF}` |
| delimited | includes `${PREF}root.txt` and CommonPrefixes `dir-a/`, `dir-b/` |

### Acceptance

Prefix and delimiter listing match the tree; keys deleted in cleanup.

### Cleanup

```bash
s3api delete-objects --bucket "${S3_BUCKET}" --delete "Objects=[{Key=${PREF}root.txt},{Key=${PREF}dir-a/one.txt},{Key=${PREF}dir-a/two.txt},{Key=${PREF}dir-b/x.txt}]" 2>/dev/null || true
```

---

## S3-TC-009 — Bucket name validation

| Field | Value |
|-------|-------|
| **Objective** | Valid CreateBucket works; invalid DNS names are rejected |
| **Automated** | `test_bucket_name_validation` |

### Steps — client

```bash
VALID="zyp-bkt-$(python3 -c 'import uuid; print(uuid.uuid4().hex[:10])')"
s3api create-bucket --bucket "${VALID}"; echo "valid_exit=$?"
s3api delete-bucket --bucket "${VALID}"; echo "delete_exit=$?"
for BAD in ab BadName bad_bucket .starts-with-dot ends-with-dash- has..doubledot; do
  s3api create-bucket --bucket "${BAD}" 2>&1 | tee "/tmp/s3-tc-009.${BAD}.err" || echo "REJECTED ${BAD}"
done
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| valid_exit / delete_exit | `0` |
| each BAD | create fails (client validation or service error) |

### Acceptance

Valid ephemeral bucket create/delete succeeds; invalid names never stick. Skip if CreateBucket NotImplemented/AccessDenied for the account.

### Cleanup

```bash
s3api delete-bucket --bucket "${VALID}" 2>/dev/null || true
```

---

## S3-TC-015 — Object key name validation

| Field | Value |
|-------|-------|
| **Objective** | Common safe/special object keys put/get; empty key rejected |
| **Automated** | `test_object_key_name_validation` |

### Steps — client

```bash
PREF="${KEY}"
for SUFFIX in "plain.txt" "with space.txt" "plus+plus.txt" "dot.dot.txt" "under_score" "uni-café"; do
  K="${PREF}/${SUFFIX}"
  echo "body:${K}" > /tmp/s3-tc-010.body
  s3api put-object --bucket "${S3_BUCKET}" --key "${K}" --body /tmp/s3-tc-010.body
  s3api get-object --bucket "${S3_BUCKET}" --key "${K}" /tmp/s3-tc-010.got
  diff -q /tmp/s3-tc-010.body /tmp/s3-tc-010.got && echo "KEY_OK ${SUFFIX}"
done
s3api put-object --bucket "${S3_BUCKET}" --key "" --body /tmp/s3-tc-010.body 2>&1 | tee /tmp/s3-tc-010.empty.err || echo "EMPTY_REJECTED"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| KEY_OK … | each candidate round-trips |
| EMPTY_REJECTED | empty key fails |

### Acceptance

Safe keys round-trip; empty key rejected; all keys deleted.

### Cleanup

```bash
# delete each KEY under ${PREF}/… created above
rm -f /tmp/s3-tc-010.*
```

---

## S3-TC-016 — Conditional DeleteObject IfMatch

| Field | Value |
|-------|-------|
| **Automated** | `test_conditional_delete_if_match` |
| **Gated** | Skip if IfMatch not enforced / NotImplemented |

### Steps

Put object → Head ETag → Delete with wrong IfMatch (expect fail) → Delete with matching IfMatch → GET fails.

### Acceptance

Precondition delete works when CES supports it; otherwise SKIP.

---

## S3-TC-017 — User metadata

| **Automated** | `test_put_get_user_metadata` |
| Put with `Metadata={color,owner}` → Head Metadata matches; GET body ok.

## S3-TC-018 — Content-Type

| **Automated** | `test_put_get_content_type` |
| Put `ContentType=text/plain` → Head ContentType starts with `text/plain`.

## S3-TC-019 — Object tagging

| **Automated** | `test_object_tagging_put_get_delete` |
| Put/Get/Delete object tags; skip if tagging unsupported.

## S3-TC-023 — Missing Get/Head

| **Automated** | `test_get_and_head_missing_object` |
| GetObject and HeadObject on absent key → ClientError.

## S3-TC-024 — Multiple object sizes

| **Automated** | `test_put_get_multiple_object_sizes` |
| 1 B, 1 KiB, 64 KiB, 1 MiB: SHA-256 + ContentLength.

## S3-TC-025 — List MaxKeys

| **Automated** | `test_list_objects_respects_max_keys` |
| Five keys; `MaxKeys=2` returns ≤2; full prefix list = 5.
