# Scale cluster validation (required dual-plane checks)

CES S3 is **NooBaa NSFS on IBM Storage Scale**. A client-only `aws s3api` pass is
**not** enough. Every object/account/bucket TC must compare **client plane** vs
**Scale plane**.

```
┌─────────────────────┐         ┌──────────────────────────────────────┐
│ Client plane        │         │ Scale / CES plane                    │
│ aws s3api / boto3   │◄───────►│ mms3, mmces, POSIX under FS mount    │
│ against CES IP:port │  NSFS   │ admin SSH + optional GPFS client     │
└─────────────────────┘         └──────────────────────────────────────┘
```

| Plane | What you prove |
|-------|----------------|
| **Client** | S3 API auth, request/response, bytes over CES endpoint |
| **Scale** | Service up; `mms3` account/bucket inventory; object bytes on GPFS; uid/gid ownership |

**Rule:** for any PUT/GET/DELETE TC, acceptance requires **both**:

1. Client API asserts (status + content), **and**
2. At least one Scale-side assert (service / `mms3` / FS hash / ownership)

Suites that are admin-only (`mms3 account …`) already run on Scale; still cross-check
with a client call when keys exist. Suites that are API-only (sanity/integrity) **must**
add the FS / `mms3` checks below.

Prerequisites: finish [00-common-setup.md](00-common-setup.md) first (`ssh_admin`, paths, keys).

---

## 1. Helpers (add to your shell session)

```bash
mms3() { ssh_admin "/usr/lpp/mmfs/bin/mms3 $*"; }

# Resolve on-disk path for an S3 object key (NSFS usually flat under bucket dir;
# some layouts nest — fall back to find by basename).
scale_find_object() {
  local key="$1"
  local direct="${S3_BUCKET_FS_PATH%/}/${key}"
  local out
  out=$(ssh_admin "if test -f $(printf %q "${direct}"); then echo ${direct}; else
    find $(printf %q "${S3_BUCKET_FS_PATH}") -type f -name $(printf %q "$(basename "${key}")") 2>/dev/null | head -1; fi")
  printf '%s' "${out}"
}

scale_sha256_object() {
  local key="$1"
  local path
  path=$(scale_find_object "${key}")
  test -n "${path}" || { echo "SCALE_OBJECT_MISSING key=${key}"; return 1; }
  ssh_admin "sha256sum $(printf %q "${path}")"
}

scale_stat_object() {
  local key="$1"
  local path
  path=$(scale_find_object "${key}")
  test -n "${path}" || { echo "SCALE_OBJECT_MISSING key=${key}"; return 1; }
  ssh_admin "ls -l $(printf %q "${path}"); stat -c 'uid=%u gid=%g size=%s' $(printf %q "${path}")"
}
```

---

## 2. Baseline — CES S3 service + inventory (run once per session)

### 2.1 Service / config on Scale

```bash
ssh_admin "/usr/lpp/mmfs/bin/mmces service list" || \
  ssh_admin "mmces service list"
mms3 config list
```

**Validation (Scale):**

| Check | Pass if |
|-------|---------|
| S3 / NooBaa | S3 (or equivalent) shown enabled / running for protocol nodes |
| ALLOW_HTTP | matches how you will test (`true` for HTTP `:6001`) |
| ports | `ENDPOINT_PORT` / `ENDPOINT_SSL_PORT` match `${S3_HTTP_ENDPOINT}` / `${S3_HTTPS_ENDPOINT}` |

### 2.2 Account inventory vs deploy

```bash
mms3 account list "${S3_ACCOUNT}"
mms3 account list
```

**Validation (Scale):**

| Check | Pass if |
|-------|---------|
| account row | `${S3_ACCOUNT}` present |
| path | `New Buckets Path` == `${S3_BUCKETS_PATH}` (or expected deploy path) |
| uid:gid | equals `${S3_UID}:${S3_GID}` |

**Compare to client:** keys from this list are the ones used in `AWS_ACCESS_KEY_ID` /
`AWS_SECRET_ACCESS_KEY` (client auth identity == Scale account).

### 2.3 Bucket inventory vs client ListBuckets

```bash
mms3 bucket list
mms3 bucket list "${S3_BUCKET}"
s3api list-buckets --query "Buckets[].Name" --output text
```

**Validation (compare):**

| Scale | Client | Pass if |
|-------|--------|---------|
| `mms3 bucket list` contains `${S3_BUCKET}` | `list-buckets` contains `${S3_BUCKET}` | **same bucket name in both planes** |
| bucket FS path under account path | `head-bucket` succeeds | FS dir exists (next check) |

```bash
ssh_admin "ls -ld ${S3_BUCKET_FS_PATH}"
```

**Validation (Scale):** directory exists; owner `${S3_UID}:${S3_GID}`.

---

## 3. Object IO — client ↔ Scale FS cross-check (use after every PUT)

### 3.1 After PutObject

```bash
# Client already did: put-object + local sha256 EXP=...
EXP=<sha256-of-local-body>

# Scale: object must exist with same hash and account ownership
scale_stat_object "${KEY}"
SCALE_HASH=$(scale_sha256_object "${KEY}" | awk '{print $1}')
echo "client_sha256=${EXP}"
echo "scale_sha256=${SCALE_HASH}"
test "${EXP}" = "${SCALE_HASH}" && echo "CLIENT_SCALE_HASH_MATCH"
```

**Validation:**

| Check | Pass if |
|-------|---------|
| object on GPFS | `scale_find_object` returns a path |
| hash | `CLIENT_SCALE_HASH_MATCH` |
| ownership | `uid=` / `gid=` match `${S3_UID}` / `${S3_GID}` (NSFS write identity) |

### 3.2 After GetObject

Client GET body hash must equal **both** the original PUT hash **and** the Scale FS hash
(same `EXP` / `SCALE_HASH` as above). If client GET matches PUT but Scale FS differs,
NSFS/layout is wrong — **FAIL**.

### 3.3 After DeleteObject

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}"
s3api list-objects-v2 --bucket "${S3_BUCKET}" --prefix "${KEY}" \
  --query "length(Contents||\`[]\`)" --output text   # expect 0

# Scale: file must be gone (or find returns empty)
path=$(scale_find_object "${KEY}" || true)
test -z "${path}" && echo "SCALE_OBJECT_GONE_OK" || echo "SCALE_OBJECT_STILL_PRESENT path=${path}"
```

**Validation:** client list empty **and** `SCALE_OBJECT_GONE_OK`.

---

## 4. Account / bucket admin TCs — Scale is primary, client confirms

| Action | Scale validation | Client validation |
|--------|------------------|-------------------|
| `mms3 account create` | `mms3 account list` shows name, uid, path | `list-buckets` with new keys succeeds |
| `mms3 account delete` | name absent from `mms3 account list` | old keys fail auth |
| `mms3 bucket create` | `mms3 bucket list` + `ls -ld` filesystemPath | `head-bucket` / put-object on that bucket |
| `mms3 bucket delete` | absent from `mms3 bucket list`; optional FS cleanup | `head-bucket` fails |

Ephemeral paths must live only under `/s3-acc/`, `/s3-scale/`, `/s3-iso-` (see common setup).

---

## 5. When Scale-side checks are N/A

| TC type | Scale check |
|---------|-------------|
| Pure negative auth (bad key) | Confirm `mms3 account list` still healthy; no FS change expected |
| Policy Deny | Optional: policy is API metadata — still verify object file still on FS while GET is denied |
| Versioning/lifecycle gated skip | If API skipped, still record `mms3 config list` / service list for the lab notes |
| Multipart complete | After complete, **same** FS hash check as §3.1 on the final key |

---

## 6. Acceptance template (copy into every object TC)

```text
Acceptance (dual-plane):
  [ ] Client API: put/get/list/delete asserts passed
  [ ] Scale mms3: account/bucket still consistent with deploy (or ephemeral expectations)
  [ ] Scale FS: after PUT, sha256(file) == sha256(client body) and uid:gid == account
  [ ] Scale FS: after DELETE, object path absent
```
