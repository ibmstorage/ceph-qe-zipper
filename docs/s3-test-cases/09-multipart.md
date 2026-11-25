# Multipart — S3-TC-090 … S3-TC-097

**Pytest:** `tests/s3/multipart/test_s3_multipart.py`
**Prerequisites:** [00-common-setup.md](00-common-setup.md).
**Part size:** non-final parts must be ≥ **5 MiB** on most S3 implementations.
**Gated:** if `create-multipart-upload` fails with AccessDenied/NotImplemented → **SKIP** suite.

```bash
export KEY="mpu-$(date +%s)-$$"
PART=$((5 * 1024 * 1024))
```

---

## S3-TC-090 — Initiate, upload parts (reordered), list, complete, SHA-256

| Field | Value |
|-------|-------|
| **Automated** | `test_multipart_initiate_upload_parts_list_complete_integrity` |
| **Plan** | S3-201…206 |

### Steps

```bash
# Body = 2*5MiB + 1024
dd if=/dev/urandom of=/tmp/s3-tc-090.body bs=1M count=10 status=none
dd if=/dev/urandom bs=1024 count=1 status=none >> /tmp/s3-tc-090.body
EXP=$(sha256sum /tmp/s3-tc-090.body | awk '{print $1}')

# Split into parts (part1=5MiB, part2=5MiB, part3=rest)
dd if=/tmp/s3-tc-090.body of=/tmp/s3-tc-090.p1 bs=1M count=5 status=none
dd if=/tmp/s3-tc-090.body of=/tmp/s3-tc-090.p2 bs=1M count=5 skip=5 status=none
dd if=/tmp/s3-tc-090.body of=/tmp/s3-tc-090.p3 bs=1 skip=$((10*1024*1024)) status=none

UPLOAD=$(s3api create-multipart-upload --bucket "${S3_BUCKET}" --key "${KEY}" \
  --query UploadId --output text)
echo "UploadId=${UPLOAD}"

# Upload OUT OF ORDER: part 2, then 1, then 3
E2=$(s3api upload-part --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}" \
  --part-number 2 --body /tmp/s3-tc-090.p2 --query ETag --output text)
E1=$(s3api upload-part --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}" \
  --part-number 1 --body /tmp/s3-tc-090.p1 --query ETag --output text)
E3=$(s3api upload-part --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}" \
  --part-number 3 --body /tmp/s3-tc-090.p3 --query ETag --output text)

s3api list-parts --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}" \
  --query "Parts[].PartNumber" --output text

cat > /tmp/s3-tc-090.complete.json <<EOF
{"Parts":[{"ETag":${E1},"PartNumber":1},{"ETag":${E2},"PartNumber":2},{"ETag":${E3},"PartNumber":3}]}
EOF
# Note: ETags from CLI already include quotes; if jq/json fails, wrap carefully.
# Safer complete via CLI file format:
# Use: --multipart-upload file://... with proper JSON quoting of ETags.

s3api complete-multipart-upload --bucket "${S3_BUCKET}" --key "${KEY}" \
  --upload-id "${UPLOAD}" --multipart-upload "file:///tmp/s3-tc-090.complete.json"

s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" /tmp/s3-tc-090.got
GOT=$(sha256sum /tmp/s3-tc-090.got | awk '{print $1}')
test "${EXP}" = "${GOT}" && echo "MPU_OK"
```

**ETag JSON tip:** AWS CLI returns ETags with quotes. Build the complete JSON so each ETag is a JSON string, e.g. `"ETag": "\"abc...\""` or use Python:

```bash
python3 - <<PY
import json, subprocess, os
# Prefer building Parts from upload-part outputs stored in env
parts = [
  {"ETag": os.environ["E1"].strip('"'), "PartNumber": 1},
  {"ETag": os.environ["E2"].strip('"'), "PartNumber": 2},
  {"ETag": os.environ["E3"].strip('"'), "PartNumber": 3},
]
# CLI often needs ETag WITH quotes inside JSON string:
for p in parts:
    et = p["ETag"]
    if not et.startswith('"'):
        p["ETag"] = f'"{et}"'
open("/tmp/s3-tc-090.complete.json","w").write(json.dumps({"Parts": parts}))
print("wrote complete json")
PY
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| create-multipart-upload | UploadId non-empty (else SKIP) |
| list-parts | includes 1 2 3 |
| MPU_OK | printed |

### Acceptance

Completed object SHA-256 matches original body.

### Cleanup

```bash
s3api abort-multipart-upload --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}" 2>/dev/null || true
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}" 2>/dev/null || true
rm -f /tmp/s3-tc-090.*
```

---

## S3-TC-091 — List incomplete then abort

| Field | Value |
|-------|-------|
| **Automated** | `test_multipart_abort_and_list_incomplete` |

### Steps

```bash
UPLOAD=$(s3api create-multipart-upload --bucket "${S3_BUCKET}" --key "${KEY}" --query UploadId --output text)
dd if=/dev/urandom of=/tmp/s3-tc-091.p1 bs=1M count=5 status=none
s3api upload-part --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}" \
  --part-number 1 --body /tmp/s3-tc-091.p1 >/dev/null

s3api list-multipart-uploads --bucket "${S3_BUCKET}" --prefix "${KEY}" \
  --query "Uploads[].UploadId" --output text | tr '\t' '\n' | grep -F "${UPLOAD}" && echo "LISTED_OK"

s3api abort-multipart-upload --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}"

s3api list-multipart-uploads --bucket "${S3_BUCKET}" --prefix "${KEY}" \
  --query "Uploads[].UploadId" --output text | tr '\t' '\n' | grep -F "${UPLOAD}" \
  && echo "STILL_THERE" || echo "ABORTED_OK"
```

### Expected result / Validation

`LISTED_OK` then `ABORTED_OK`.

### Acceptance

Incomplete upload listable; Abort removes UploadId.

### Cleanup

Abort again if needed; `rm -f /tmp/s3-tc-091.p1`.

---

## S3-TC-092 — Retry same part number

| Field | Value |
|-------|-------|
| **Automated** | `test_multipart_retry_same_part_number` |

### Steps

```bash
dd if=/dev/urandom of=/tmp/s3-tc-092.first bs=1M count=5 status=none
dd if=/dev/urandom of=/tmp/s3-tc-092.second bs=1M count=5 status=none
dd if=/dev/urandom of=/tmp/s3-tc-092.tail bs=1024 count=1 status=none
cat /tmp/s3-tc-092.second /tmp/s3-tc-092.tail > /tmp/s3-tc-092.expect
EXP=$(sha256sum /tmp/s3-tc-092.expect | awk '{print $1}')

UPLOAD=$(s3api create-multipart-upload --bucket "${S3_BUCKET}" --key "${KEY}" --query UploadId --output text)
s3api upload-part --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}" \
  --part-number 1 --body /tmp/s3-tc-092.first >/dev/null
E1=$(s3api upload-part --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}" \
  --part-number 1 --body /tmp/s3-tc-092.second --query ETag --output text)
E2=$(s3api upload-part --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}" \
  --part-number 2 --body /tmp/s3-tc-092.tail --query ETag --output text)
# Build complete JSON with E1,E2 then:
s3api complete-multipart-upload --bucket "${S3_BUCKET}" --key "${KEY}" \
  --upload-id "${UPLOAD}" --multipart-upload file:///tmp/s3-tc-092.complete.json
s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" /tmp/s3-tc-092.got
cmp /tmp/s3-tc-092.expect /tmp/s3-tc-092.got && echo "RETRY_OK"
```

### Expected result / Validation

`RETRY_OK` — object equals **second** part1 + tail (not first).

### Acceptance

Last upload for a PartNumber wins.

### Cleanup

Abort/delete object; remove `/tmp/s3-tc-092.*`.

---

## S3-TC-093 — Invalid part number rejected

| Field | Value |
|-------|-------|
| **Automated** | `test_multipart_invalid_part_number_rejected` |

### Steps

```bash
UPLOAD=$(s3api create-multipart-upload --bucket "${S3_BUCKET}" --key "${KEY}" --query UploadId --output text)
dd if=/dev/urandom of=/tmp/s3-tc-093.p bs=1024 count=1 status=none
s3api upload-part --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}" \
  --part-number 0 --body /tmp/s3-tc-093.p
echo "exit=$?"
```

### Expected result / Validation

Exit **non-zero** (invalid part number).

### Acceptance

PartNumber `0` rejected.

### Cleanup

```bash
s3api abort-multipart-upload --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}" 2>/dev/null || true
rm -f /tmp/s3-tc-093.p
```

---

## S3-TC-094 — Complete with missing part fails

| Field | Value |
|-------|-------|
| **Automated** | `test_multipart_complete_with_missing_part_fails` |

### Steps

```bash
UPLOAD=$(s3api create-multipart-upload --bucket "${S3_BUCKET}" --key "${KEY}" --query UploadId --output text)
dd if=/dev/urandom of=/tmp/s3-tc-094.p1 bs=1M count=5 status=none
E1=$(s3api upload-part --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}" \
  --part-number 1 --body /tmp/s3-tc-094.p1 --query ETag --output text)
# Complete listing part 2 that was never uploaded:
python3 - <<PY
import json, os
e1=os.environ.get("E1","")
# set E1 in env before running, or hardcode from shell
PY
# Build JSON Parts: part1 real etag, part2 bogus "\"missing\""
s3api complete-multipart-upload --bucket "${S3_BUCKET}" --key "${KEY}" \
  --upload-id "${UPLOAD}" --multipart-upload file:///tmp/s3-tc-094.complete.json
echo "exit=$?"
```

### Expected result / Validation

Complete exits **non-zero**.

### Acceptance

Missing part causes complete failure.

### Cleanup

Abort upload; `rm -f /tmp/s3-tc-094.*`.

---

## S3-TC-095 — Concurrent part uploads

| Field | Value |
|-------|-------|
| **Automated** | `test_multipart_concurrent_parts` |

### Steps

```bash
dd if=/dev/urandom of=/tmp/s3-tc-095.body bs=1M count=15 status=none
EXP=$(sha256sum /tmp/s3-tc-095.body | awk '{print $1}')
# Split into 3 x 5MiB parts p1 p2 p3
UPLOAD=$(s3api create-multipart-upload --bucket "${S3_BUCKET}" --key "${KEY}" --query UploadId --output text)

# Upload in parallel
s3api upload-part --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}" --part-number 1 --body /tmp/s3-tc-095.p1 --query ETag --output text > /tmp/e1 &
s3api upload-part --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}" --part-number 2 --body /tmp/s3-tc-095.p2 --query ETag --output text > /tmp/e2 &
s3api upload-part --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}" --part-number 3 --body /tmp/s3-tc-095.p3 --query ETag --output text > /tmp/e3 &
wait
# Build complete JSON from /tmp/e1 e2 e3 → complete → get → hash
```

### Expected result / Validation

`sha256(get) == EXP`.

### Acceptance

Parallel UploadPart composes correct object.

### Cleanup

Abort/delete; remove temp files.

---

## S3-TC-096 — UploadPartCopy

| Field | Value |
|-------|-------|
| **Automated** | `test_multipart_part_copy_from_existing_object` |
| **Gated** | Skip if UploadPartCopy unsupported |

### Steps

```bash
SRC="${KEY}-src"
dd if=/dev/urandom of=/tmp/s3-tc-096.src bs=1M count=5 status=none
s3api put-object --bucket "${S3_BUCKET}" --key "${SRC}" --body /tmp/s3-tc-096.src
UPLOAD=$(s3api create-multipart-upload --bucket "${S3_BUCKET}" --key "${KEY}" --query UploadId --output text)
E1=$(s3api upload-part-copy --bucket "${S3_BUCKET}" --key "${KEY}" --upload-id "${UPLOAD}" \
  --part-number 1 --copy-source "${S3_BUCKET}/${SRC}" --query CopyPartResult.ETag --output text)
# complete with E1 → get KEY → cmp to src
```

### Expected result / Validation

GET completed object equals source file (byte-for-byte).
If `upload-part-copy` fails with NotImplemented/AccessDenied → **SKIP**.

### Acceptance

Part-copy composes matching object when supported.

### Cleanup

Abort/delete `${KEY}` and `${SRC}`; remove temps.

---

## S3-TC-097 — Abort mid-MPU then fresh complete

| Field | Value |
|-------|-------|
| **Automated** | `test_multipart_abort_then_fresh_complete` |

### Steps

Initiate → upload one part → abort → new initiate on same key → upload all parts → complete → GET SHA-256 matches.

### Acceptance

Cancel does not block a later successful MPU on the same key.
