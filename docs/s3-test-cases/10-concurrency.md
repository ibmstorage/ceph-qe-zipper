# Concurrency — S3-TC-100 … S3-TC-104

**Pytest:** `tests/s3/concurrency/test_s3_concurrency.py`
**Prerequisites:** [00-common-setup.md](00-common-setup.md).
**Workers:** lab default **5** (automated); manual may use background jobs.

```bash
export KEY="conc-$(date +%s)-$$"
W=5
```

---

## S3-TC-100 — Concurrent PUT distinct keys

| Field | Value |
|-------|-------|
| **Automated** | `test_concurrent_put_distinct_keys` |

### Steps

```bash
for i in $(seq 0 $((W-1))); do
  printf 'c-%s-%s' "${KEY}" "${i}" > "/tmp/c-${i}.body"
  s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}-${i}" --body "/tmp/c-${i}.body" &
done
wait

for i in $(seq 0 $((W-1))); do
  s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}-${i}" "/tmp/c-${i}.got"
  cmp "/tmp/c-${i}.body" "/tmp/c-${i}.got" && echo "PUT_${i}_OK"
done
```

### Expected result / Validation

Every `PUT_i_OK` printed.

### Acceptance

All parallel distinct-key PUTs readable with matching bodies.

### Cleanup

```bash
for i in $(seq 0 $((W-1))); do
  s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}-${i}" 2>/dev/null || true
done
rm -f /tmp/c-*.body /tmp/c-*.got
```

---

## S3-TC-101 — Concurrent GET distinct keys

| Field | Value |
|-------|-------|
| **Automated** | `test_concurrent_get_distinct_keys` |

### Steps

```bash
for i in $(seq 0 $((W-1))); do
  printf '%s-g%s' "${KEY}" "${i}" > "/tmp/g-${i}.body"
  s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}-g${i}" --body "/tmp/g-${i}.body"
done

for i in $(seq 0 $((W-1))); do
  s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}-g${i}" "/tmp/g-${i}.got" &
done
wait

for i in $(seq 0 $((W-1))); do
  cmp "/tmp/g-${i}.body" "/tmp/g-${i}.got" && echo "GET_${i}_OK"
done
```

### Expected result / Validation

Every `GET_i_OK` printed.

### Acceptance

Parallel GETs return correct bodies.

### Cleanup

Delete `${KEY}-g*` keys; remove `/tmp/g-*`.

---

## S3-TC-102 — Concurrent PUT same key (last writer wins)

| Field | Value |
|-------|-------|
| **Automated** | `test_concurrent_put_same_key_last_writer_wins` |

### Steps

```bash
for i in $(seq 0 $((W-1))); do
  printf 'writer-%s' "${i}" > "/tmp/w-${i}.body"
  s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body "/tmp/w-${i}.body" &
done
wait

s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" /tmp/w-final.got
# Final body must equal one of writer-0 .. writer-(W-1)
FOUND=0
for i in $(seq 0 $((W-1))); do
  if cmp -s "/tmp/w-${i}.body" /tmp/w-final.got; then FOUND=1; echo "MATCHED_writer_${i}"; fi
done
test "${FOUND}" = 1 && echo "RACE_OK"
```

### Expected result / Validation

`RACE_OK` — final object is exactly one of the writers’ bodies (coherent, not truncated garbage).

### Acceptance

Same-key race leaves a valid writer payload.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}" 2>/dev/null || true
rm -f /tmp/w-*.body /tmp/w-final.got
```

---

## S3-TC-103 — Mixed PUT/GET/LIST/DELETE

| Field | Value |
|-------|-------|
| **Automated** | `test_mixed_put_get_list_delete` |

### Steps

```bash
mixed_one() {
  local i=$1
  local k="${KEY}-m${i}"
  printf 'mix-%s' "${i}" > "/tmp/m-${i}.body"
  s3api put-object --bucket "${S3_BUCKET}" --key "${k}" --body "/tmp/m-${i}.body"
  s3api get-object --bucket "${S3_BUCKET}" --key "${k}" "/tmp/m-${i}.got"
  cmp "/tmp/m-${i}.body" "/tmp/m-${i}.got"
  s3api list-objects-v2 --bucket "${S3_BUCKET}" --prefix "${KEY}" >/dev/null
  s3api delete-object --bucket "${S3_BUCKET}" --key "${k}"
  echo "MIX_${i}_OK"
}

for i in $(seq 0 $((W-1))); do mixed_one "$i" & done
wait

COUNT=$(s3api list-objects-v2 --bucket "${S3_BUCKET}" --prefix "${KEY}" \
  --query "length(Contents||\`[]\`)" --output text)
echo "remaining=${COUNT}"
test "${COUNT}" = "0" && echo "PREFIX_EMPTY_OK"
```

### Expected result / Validation

All `MIX_i_OK`; `PREFIX_EMPTY_OK`.

### Acceptance

Mixed concurrent ops complete; prefix clean.

### Cleanup

Delete any leftover `${KEY}-m*` keys; remove `/tmp/m-*`.

---

## S3-TC-104 — Many small objects

| Field | Value |
|-------|-------|
| **Automated** | `test_many_small_objects` |
| **Count** | 40 |

### Steps

```bash
N=40
for i in $(seq -w 0 $((N-1))); do
  # i as 000..039
  :
done
for i in $(seq 0 $((N-1))); do
  printf -v IDX "%03d" "${i}"
  printf 'x' > /tmp/small.body
  s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}/small-${IDX}" --body /tmp/small.body
done

s3api list-objects-v2 --bucket "${S3_BUCKET}" --prefix "${KEY}/" \
  --query "length(Contents)" --output text | tee /tmp/s3-tc-104.count
test "$(cat /tmp/s3-tc-104.count)" = "40" && echo "COUNT_OK"

# Spot-check hashes
s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}/small-000" /tmp/small.got
test "$(wc -c </tmp/small.got)" = "1" && echo "SAMPLE_OK"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| COUNT_OK | list length 40 |
| SAMPLE_OK | sample object is 1 byte |

### Acceptance

All 40 keys listed; content intact.

### Cleanup

```bash
# Delete all under prefix (loop or delete-objects batch)
for i in $(seq 0 39); do
  printf -v IDX "%03d" "${i}"
  s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}/small-${IDX}" 2>/dev/null || true
done
rm -f /tmp/small.body /tmp/small.got /tmp/s3-tc-104.count
```
