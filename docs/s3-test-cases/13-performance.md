# Performance probes — S3-TC-130 … S3-TC-131

**Pytest:** `tests/s3/performance/test_s3_performance.py`
**Prerequisites:** [00-common-setup.md](00-common-setup.md).
These are **soft** probes (broken endpoint fails), not a full benchmark matrix.

```bash
export KEY="perf-$(date +%s)-$$"
```

---

## S3-TC-130 — 4 KiB latency probe

| Field | Value |
|-------|-------|
| **Automated** | `test_small_object_latency_probe` |
| **Iterations** | 8 |
| **Soft ceiling** | PUT p50 < 30s; GET p50 < 30s |

### Steps

```bash
dd if=/dev/zero of=/tmp/s3-tc-130.body bs=4096 count=1 status=none
: > /tmp/s3-tc-130.put.times
: > /tmp/s3-tc-130.get.times

for i in $(seq 0 7); do
  K="${KEY}-p${i}"
  T0=$(date +%s.%N)
  s3api put-object --bucket "${S3_BUCKET}" --key "${K}" --body /tmp/s3-tc-130.body
  T1=$(date +%s.%N)
  s3api get-object --bucket "${S3_BUCKET}" --key "${K}" "/tmp/s3-tc-130-${i}.got"
  T2=$(date +%s.%N)
  cmp /tmp/s3-tc-130.body "/tmp/s3-tc-130-${i}.got"
  python3 - <<PY
t0=float("${T0}"); t1=float("${T1}"); t2=float("${T2}")
open("/tmp/s3-tc-130.put.times","a").write(f"{t1-t0}\\n")
open("/tmp/s3-tc-130.get.times","a").write(f"{t2-t1}\\n")
print(f"iter ${i}: put={t1-t0:.3f}s get={t2-t1:.3f}s")
PY
done

python3 - <<'PY'
import statistics
puts=[float(x) for x in open("/tmp/s3-tc-130.put.times")]
gets=[float(x) for x in open("/tmp/s3-tc-130.get.times")]
pp, gp = statistics.median(puts), statistics.median(gets)
print(f"PUT_p50={pp:.3f}s GET_p50={gp:.3f}s")
assert pp < 30.0, pp
assert gp < 30.0, gp
print("LATENCY_OK")
PY
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| each cmp | silent success |
| LATENCY_OK | printed |
| p50 | PUT and GET each < 30 seconds |

### Acceptance

All iterations succeed; soft latency ceilings hold.

### Cleanup

```bash
for i in $(seq 0 7); do
  s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}-p${i}" 2>/dev/null || true
done
rm -f /tmp/s3-tc-130*
```

---

## S3-TC-131 — 1 MiB throughput probe

| Field | Value |
|-------|-------|
| **Automated** | `test_medium_object_throughput_probe` |
| **Soft ceiling** | each PUT/GET < 120s |

### Steps

```bash
dd if=/dev/zero of=/tmp/s3-tc-131.body bs=1M count=1 status=none
K="${KEY}-1m"
T0=$(date +%s.%N)
s3api put-object --bucket "${S3_BUCKET}" --key "${K}" --body /tmp/s3-tc-131.body
T1=$(date +%s.%N)
s3api get-object --bucket "${S3_BUCKET}" --key "${K}" /tmp/s3-tc-131.got
T2=$(date +%s.%N)
cmp /tmp/s3-tc-131.body /tmp/s3-tc-131.got && echo "CONTENT_OK"
python3 - <<PY
put=float("${T1}")-float("${T0}"); get=float("${T2}")-float("${T1}")
print(f"put={put:.3f}s get={get:.3f}s")
assert put < 120.0 and get < 120.0
print("TIME_OK")
PY
```

### Expected result / Validation

`CONTENT_OK` and `TIME_OK`.

### Acceptance

1 MiB round-trip matches and finishes under 120s per op.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}-1m" 2>/dev/null || true
rm -f /tmp/s3-tc-131.body /tmp/s3-tc-131.got
```
