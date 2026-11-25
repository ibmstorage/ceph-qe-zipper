# Account admin — S3-TC-060 … S3-TC-071

**Pytest:** `tests/s3/accounts/test_s3_account_admin.py`
**Prerequisites:** [00-common-setup.md](00-common-setup.md). All ephemeral trees under `${FS_MOUNT}/s3-acc/`.

```bash
export RUN_ID=$(python3 -c 'import uuid; print(uuid.uuid4().hex[:10])')
# uid band away from 9101 / 9300
export ACC_UID=$((9400 + (16#${RUN_ID:0:4} % 400)))
export ACC_GID=${ACC_UID}
mms3() { ssh_admin "/usr/lpp/mmfs/bin/mms3 $*"; }
fresh_path() {
  local p="$1"
  ssh_admin "rm -rf -- '${p}'"
}
```

---

## S3-TC-060 — Create → list → bucket IO → delete

| Field | Value |
|-------|-------|
| **Objective** | Happy-path account lifecycle with put/get SHA-256 |
| **Automated** | `test_account_create_list_delete_and_io` |
| **ces_s3** | S3acc02/29/30/43/49/58 |

### Steps

```bash
NAME="zyp-acc-${RUN_ID}"
PATH_A="${FS_MOUNT}/s3-acc/${RUN_ID}"
BKT="acc-bkt-${RUN_ID}"
BPATH="${PATH_A}/${BKT}"
fresh_path "${PATH_A}"
mms3 account delete "${NAME}" 2>/dev/null || true

CREATE=$(mms3 account create "${NAME}" --uid "${ACC_UID}" --gid "${ACC_GID}" --newBucketsPath "${PATH_A}")
printf '%s\n' "${CREATE}"
# Export ACC / SEC from create output

LIST=$(mms3 account list "${NAME}")
printf '%s\n' "${LIST}"
echo "${LIST}" | grep -F "${NAME}"
echo "${LIST}" | grep -F "${ACC_UID}"
echo "${LIST}" | grep -F "${PATH_A}"

# Auth smoke
AWS_ACCESS_KEY_ID="${ACC}" AWS_SECRET_ACCESS_KEY="${SEC}" \
  aws --endpoint-url "${S3_ENDPOINT}" --no-verify-ssl s3api list-buckets

fresh_path "${BPATH}"
mms3 bucket create "${BKT}" --accountName "${NAME}" --filesystemPath "${BPATH}"

printf 'account-admin-%s' "${RUN_ID}" > /tmp/s3-tc-060.body
EXP=$(sha256sum /tmp/s3-tc-060.body | awk '{print $1}')
AWS_ACCESS_KEY_ID="${ACC}" AWS_SECRET_ACCESS_KEY="${SEC}" \
  aws --endpoint-url "${S3_ENDPOINT}" --no-verify-ssl \
  s3api put-object --bucket "${BKT}" --key "k-${RUN_ID}" --body /tmp/s3-tc-060.body
AWS_ACCESS_KEY_ID="${ACC}" AWS_SECRET_ACCESS_KEY="${SEC}" \
  aws --endpoint-url "${S3_ENDPOINT}" --no-verify-ssl \
  s3api get-object --bucket "${BKT}" --key "k-${RUN_ID}" /tmp/s3-tc-060.got
GOT=$(sha256sum /tmp/s3-tc-060.got | awk '{print $1}')
test "${EXP}" = "${GOT}" && echo "IO_OK"

mms3 bucket delete "${BKT}"
mms3 account delete "${NAME}"
mms3 account list | grep -F "${NAME}" && echo "STILL_THERE" || echo "DELETED_OK"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| create | success + keys |
| list | contains name, uid, path |
| list-buckets | exit 0 with new keys |
| IO_OK | printed |
| DELETED_OK | printed |

### Acceptance

Full lifecycle with integrity; account gone after delete.

### Cleanup

```bash
mms3 bucket delete "acc-bkt-${RUN_ID}" 2>/dev/null || true
mms3 account delete "zyp-acc-${RUN_ID}" 2>/dev/null || true
ssh_admin "rm -rf -- '${FS_MOUNT}/s3-acc/${RUN_ID}'" || true
rm -f /tmp/s3-tc-060.body /tmp/s3-tc-060.got
```

---

## S3-TC-061 — Duplicate account create rejected

| Field | Value |
|-------|-------|
| **Automated** | `test_account_create_duplicate_rejected` |
| **ces_s3** | S3acc14 |

### Steps

```bash
NAME="zyp-acc-${RUN_ID}-dup"
PATH_A="${FS_MOUNT}/s3-acc/${RUN_ID}-dup"
fresh_path "${PATH_A}"
mms3 account delete "${NAME}" 2>/dev/null || true
mms3 account create "${NAME}" --uid "${ACC_UID}" --gid "${ACC_GID}" --newBucketsPath "${PATH_A}"
# Second create MUST fail:
mms3 account create "${NAME}" --uid "${ACC_UID}" --gid "${ACC_GID}" --newBucketsPath "${PATH_A}"
echo "exit=$?"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| first create | exit `0` |
| second create | exit **non-zero**; error about existing account |

### Acceptance

Duplicate create rejected.

### Cleanup

```bash
mms3 account delete "zyp-acc-${RUN_ID}-dup" 2>/dev/null || true
ssh_admin "rm -rf -- '${FS_MOUNT}/s3-acc/${RUN_ID}-dup'" || true
```

---

## S3-TC-062 — Missing required flags rejected

| Field | Value |
|-------|-------|
| **Automated** | `test_account_create_missing_required_flags_rejected` |
| **ces_s3** | S3acc03–07 |

### Steps (run each case)

```bash
NAME="zyp-bad-${RUN_ID}"

# missing-gid
mms3 account create "${NAME}" --uid 9501 --newBucketsPath "${FS_MOUNT}/s3-acc/${RUN_ID}-miss"; echo "exit_gid=$?"

# missing-uid-and-path
mms3 account create "${NAME}" --gid 9501; echo "exit_uid_path=$?"

# missing-path
mms3 account create "${NAME}" --uid 9501 --gid 9501; echo "exit_path=$?"

mms3 account list | grep -F "${NAME}" && echo "LEAK" || echo "NO_LEAK"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| each incomplete create | non-zero exit |
| NO_LEAK | printed |

### Acceptance

Incomplete argv rejected; no account left.

### Cleanup

```bash
mms3 account delete "zyp-bad-${RUN_ID}" 2>/dev/null || true
```

---

## S3-TC-063 — Negative uid/gid rejected

| Field | Value |
|-------|-------|
| **Automated** | `test_account_create_negative_uid_gid_rejected` |
| **ces_s3** | S3acc08/09/12 |

### Steps

```bash
NAME="zyp-neg-${RUN_ID}"
PATH_A="${FS_MOUNT}/s3-acc/${RUN_ID}-neg"
mms3 account create "${NAME}" --uid -1 --gid 9502 --newBucketsPath "${PATH_A}"; echo e1=$?
mms3 account create "${NAME}" --uid 9502 --gid -1 --newBucketsPath "${PATH_A}"; echo e2=$?
mms3 account create "${NAME}" --uid -5 --gid -5 --newBucketsPath "${PATH_A}"; echo e3=$?
```

### Expected result / Validation

All three exits **non-zero**.

### Acceptance

Negative identities rejected.

### Cleanup

None expected (no account). `mms3 account delete` if somehow created.

---

## S3-TC-064 — Path outside GPFS rejected

| Field | Value |
|-------|-------|
| **Automated** | `test_account_create_invalid_bucket_path_rejected` |
| **ces_s3** | S3acc15/76 |

### Steps

```bash
NAME="zyp-path-${RUN_ID}"
mms3 account create "${NAME}" --uid 9510 --gid 9510 --newBucketsPath "/tmp/zypper-not-gpfs-${RUN_ID}"
echo "exit=$?"
```

### Expected result / Validation

Exit **non-zero** (invalid / non-GPFS path).

### Acceptance

Create fails; no account.

### Cleanup

```bash
mms3 account delete "zyp-path-${RUN_ID}" 2>/dev/null || true
```

---

## S3-TC-065 — Delete then recreate

| Field | Value |
|-------|-------|
| **Automated** | `test_account_create_delete_recreate` |
| **ces_s3** | S3acc23 |

### Steps

```bash
NAME="zyp-acc-${RUN_ID}-rc"
PATH_A="${FS_MOUNT}/s3-acc/${RUN_ID}-rc"
fresh_path "${PATH_A}"
mms3 account create "${NAME}" --uid "${ACC_UID}" --gid "${ACC_GID}" --newBucketsPath "${PATH_A}"
mms3 account delete "${NAME}"
mms3 account list | grep -F "${NAME}" && echo "STILL" || echo "GONE"
fresh_path "${PATH_A}"   # so second create owns mkdir/chown
AGAIN=$(mms3 account create "${NAME}" --uid "${ACC_UID}" --gid "${ACC_GID}" --newBucketsPath "${PATH_A}")
printf '%s\n' "${AGAIN}"
# Parse keys — access length >= 16
mms3 account list "${NAME}" | grep -F "${NAME}" && echo "RECREATE_OK"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| GONE | after first delete |
| second create | exit 0 + keys |
| RECREATE_OK | printed |

### Acceptance

Same name reusable after delete + fresh path.

### Cleanup

```bash
mms3 account delete "zyp-acc-${RUN_ID}-rc" 2>/dev/null || true
ssh_admin "rm -rf -- '${FS_MOUNT}/s3-acc/${RUN_ID}-rc'" || true
```

---

## S3-TC-066 — List nonexistent account

| Field | Value |
|-------|-------|
| **Automated** | `test_account_list_nonexistent_rejected_or_empty` |
| **ces_s3** | S3acc31 |

### Steps

```bash
MISSING="zyp-missing-${RUN_ID}"
mms3 account list "${MISSING}"; echo "exit=$?"
# If exit 0, inspect output — must NOT invent the account as a Name row
```

### Expected result / Validation

Either non-zero exit **or** output does not contain `${MISSING}` as an account name.

### Acceptance

No false-positive account.

### Cleanup

None.

---

## S3-TC-067 — List by uid:gid

| Field | Value |
|-------|-------|
| **Automated** | `test_account_list_by_uid_gid` |
| **ces_s3** | S3acc32/33 |

### Steps

```bash
NAME="zyp-acc-${RUN_ID}-ug"
PATH_A="${FS_MOUNT}/s3-acc/${RUN_ID}-ug"
fresh_path "${PATH_A}"
mms3 account create "${NAME}" --uid "${ACC_UID}" --gid "${ACC_GID}" --newBucketsPath "${PATH_A}"
mms3 account list "${ACC_UID}:${ACC_GID}" | tee /tmp/s3-tc-067.out
grep -F "${NAME}" /tmp/s3-tc-067.out && echo "FILTER_OK"
```

### Expected result / Validation

`FILTER_OK` printed.

### Acceptance

uid:gid filter includes the account.

### Cleanup

```bash
mms3 account delete "zyp-acc-${RUN_ID}-ug" 2>/dev/null || true
ssh_admin "rm -rf -- '${FS_MOUNT}/s3-acc/${RUN_ID}-ug'" || true
```

---

## S3-TC-068 — Update access and secret keys

| Field | Value |
|-------|-------|
| **Automated** | `test_account_update_access_and_secret_keys` |
| **ces_s3** | S3acc78/80 |

### Steps

```bash
NAME="zyp-acc-${RUN_ID}-upd"
PATH_A="${FS_MOUNT}/s3-acc/${RUN_ID}-upd"
fresh_path "${PATH_A}"
CREATE=$(mms3 account create "${NAME}" --uid "${ACC_UID}" --gid "${ACC_GID}" --newBucketsPath "${PATH_A}")
# OLD_ACC / OLD_SEC from CREATE

NEW_ACC="ZY$(python3 -c 'import uuid; print(uuid.uuid4().hex[:18].upper())')"
NEW_SEC="$(python3 -c 'import uuid; print(uuid.uuid4().hex + uuid.uuid4().hex[:8])')"
mms3 account update "${NAME}" --accessKey="${NEW_ACC}" --secretKey="${NEW_SEC}"

LIST=$(mms3 account list "${NAME}")
echo "${LIST}" | grep -F "${NEW_ACC}" && echo "LIST_NEW_OK"

# Old keys must fail
AWS_ACCESS_KEY_ID="${OLD_ACC}" AWS_SECRET_ACCESS_KEY="${OLD_SEC}" \
  aws --endpoint-url "${S3_ENDPOINT}" --no-verify-ssl s3api list-buckets; echo "old_exit=$?"

# New keys must work
AWS_ACCESS_KEY_ID="${NEW_ACC}" AWS_SECRET_ACCESS_KEY="${NEW_SEC}" \
  aws --endpoint-url "${S3_ENDPOINT}" --no-verify-ssl s3api list-buckets; echo "new_exit=$?"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| LIST_NEW_OK | printed |
| old_exit | non-zero |
| new_exit | `0` |

### Acceptance

Key rotation enforced.

### Cleanup

```bash
mms3 account delete "zyp-acc-${RUN_ID}-upd" 2>/dev/null || true
ssh_admin "rm -rf -- '${FS_MOUNT}/s3-acc/${RUN_ID}-upd'" || true
```

---

## S3-TC-069 — Update newBucketsPath

| Field | Value |
|-------|-------|
| **Automated** | `test_account_update_new_buckets_path` |
| **ces_s3** | S3acc83 |

### Steps

```bash
NAME="zyp-acc-${RUN_ID}-np"
P1="${FS_MOUNT}/s3-acc/${RUN_ID}-np1"
P2="${FS_MOUNT}/s3-acc/${RUN_ID}-np2"
fresh_path "${P1}"; fresh_path "${P2}"
mms3 account create "${NAME}" --uid "${ACC_UID}" --gid "${ACC_GID}" --newBucketsPath "${P1}"
mms3 account update "${NAME}" --newBucketsPath="${P2}" --force \
  || mms3 account update "${NAME}" --newBucketsPath="${P2}"
mms3 account list "${NAME}" | tee /tmp/s3-tc-069.out
grep -F "${P2}" /tmp/s3-tc-069.out && echo "PATH2_OK"
```

### Expected result / Validation

`PATH2_OK` printed (list shows new path).

### Acceptance

Path update reflected in list.

### Cleanup

```bash
mms3 account delete "zyp-acc-${RUN_ID}-np" 2>/dev/null || true
ssh_admin "rm -rf -- '${FS_MOUNT}/s3-acc/${RUN_ID}-np1' '${FS_MOUNT}/s3-acc/${RUN_ID}-np2'" || true
```

---

## S3-TC-070 — Create with explicit access/secret

| Field | Value |
|-------|-------|
| **Automated** | `test_account_create_with_explicit_access_secret` |
| **ces_s3** | S3acc65–69 happy |

### Steps

```bash
NAME="zyp-acc-${RUN_ID}-ak"
PATH_A="${FS_MOUNT}/s3-acc/${RUN_ID}-ak"
ACCESS="AK$(python3 -c 'import uuid; print(uuid.uuid4().hex[:18].upper())')"
# mms3 requires secret length 40, alphanumeric (plus optional + /).
SECRET="$(python3 -c 'import uuid; print(uuid.uuid4().hex + uuid.uuid4().hex[:8])')"
fresh_path "${PATH_A}"
mms3 account create "${NAME}" --uid "${ACC_UID}" --gid "${ACC_GID}" \
  --newBucketsPath "${PATH_A}" --accessKey "${ACCESS}" --secretKey "${SECRET}"
mms3 account list "${NAME}" | grep -F "${ACCESS}" && echo "EXPLICIT_OK"
AWS_ACCESS_KEY_ID="${ACCESS}" AWS_SECRET_ACCESS_KEY="${SECRET}" \
  aws --endpoint-url "${S3_ENDPOINT}" --no-verify-ssl s3api list-buckets; echo "api_exit=$?"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| EXPLICIT_OK | printed |
| api_exit | `0` |

### Acceptance

Caller-supplied keys stored and usable.

### Cleanup

```bash
mms3 account delete "zyp-acc-${RUN_ID}-ak" 2>/dev/null || true
ssh_admin "rm -rf -- '${FS_MOUNT}/s3-acc/${RUN_ID}-ak'" || true
```

---

## S3-TC-071 — Invalid short keys rejected

| Field | Value |
|-------|-------|
| **Automated** | `test_account_create_invalid_access_key_rejected` |
| **ces_s3** | S3acc65 |

### Steps

```bash
NAME="zyp-acc-${RUN_ID}-badak"
PATH_A="${FS_MOUNT}/s3-acc/${RUN_ID}-badak"
fresh_path "${PATH_A}"
mms3 account create "${NAME}" --uid "${ACC_UID}" --gid "${ACC_GID}" \
  --newBucketsPath "${PATH_A}" --accessKey "short" --secretKey "also-too-short"
echo "exit=$?"
```

### Expected result / Validation

Exit **non-zero**.

### Acceptance

Invalid key material rejected.

### Cleanup

```bash
mms3 account delete "zyp-acc-${RUN_ID}-badak" 2>/dev/null || true
ssh_admin "rm -rf -- '${FS_MOUNT}/s3-acc/${RUN_ID}-badak'" || true
```
