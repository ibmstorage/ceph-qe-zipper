# Accounts — S3-TC-050 … S3-TC-053

**Pytest:** `tests/s3/accounts/test_s3_accounts.py`
**Prerequisites:** [00-common-setup.md](00-common-setup.md).

```bash
export RUN_ID=$(python3 -c 'import uuid; print(uuid.uuid4().hex[:10])')
export KEY="acct-${RUN_ID}"
```

---

## S3-TC-050 — Account list includes setup

| Field | Value |
|-------|-------|
| **Objective** | Deploy account listed with parseable keys |
| **Automated** | `test_account_list_includes_setup` |

### Steps

```bash
OUT=$(ssh_admin "/usr/lpp/mmfs/bin/mms3 account list ${S3_ACCOUNT}")
printf '%s\n' "${OUT}"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| name | output contains `${S3_ACCOUNT}` |
| access key | a token ≥ 16 chars in the Access Key column |
| secret key | a token ≥ 20 chars in the Secret Key column |
| exit | SSH/`mms3` exit `0` |

### Acceptance

Account listed; keys meet length floors.

### Cleanup

None (deploy account stays).

---

## S3-TC-051 — Account keys work for API

| Field | Value |
|-------|-------|
| **Objective** | Deploy keys put/get |
| **Automated** | `test_account_keys_work_for_api` |

### Steps

```bash
printf 'account-ok' > /tmp/s3-tc-051.body
s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body /tmp/s3-tc-051.body
s3api get-object --bucket "${S3_BUCKET}" --key "${KEY}" /tmp/s3-tc-051.got
cmp /tmp/s3-tc-051.body /tmp/s3-tc-051.got && echo "KEYS_OK"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| KEYS_OK | printed |

### Acceptance

GET == PUT body.

### Cleanup

```bash
s3api delete-object --bucket "${S3_BUCKET}" --key "${KEY}" 2>/dev/null || true
rm -f /tmp/s3-tc-051.body /tmp/s3-tc-051.got
```

---

## S3-TC-052 — Second account isolation

| Field | Value |
|-------|-------|
| **Objective** | Second account cannot write primary deploy bucket |
| **Automated** | `test_second_account_isolation` |

### Prerequisites (extra)

Do **not** pre-mkdir the path — let `mms3` create it (avoids “directory already exists” note). If a leftover path exists, remove it first.

```bash
OTHER="zyp-iso-${RUN_ID}"
OTHER_UID=$((S3_UID + 50))
OTHER_GID=$((S3_GID + 50))
OTHER_PATH="${FS_MOUNT}/s3-iso-${RUN_ID}"

# Drop leftover account/path if re-running
ssh_admin "/usr/lpp/mmfs/bin/mms3 account delete ${OTHER}" 2>/dev/null || true
ssh_admin "rm -rf -- '${OTHER_PATH}'"
```

### Steps

1. Create second account (mms3 owns mkdir/chown):

```bash
CREATE_OUT=$(ssh_admin "/usr/lpp/mmfs/bin/mms3 account create ${OTHER} --uid ${OTHER_UID} --gid ${OTHER_GID} --newBucketsPath ${OTHER_PATH}")
printf '%s\n' "${CREATE_OUT}"
```

**Expected:** `Account … created successfully` plus Access/Secret keys.
**Not expected as failure:** informational notes only if you pre-created the dir (avoid that).

2. Parse keys from create output (or `mms3 account list ${OTHER}`) into env:

```bash
# Example — paste from create output:
export OTHER_ACCESS='<access-from-create>'
export OTHER_SECRET='<secret-from-create>'
```

3. Attempt PUT to **primary** bucket with other credentials:

```bash
printf 'nope' > /tmp/s3-tc-052.body
AWS_ACCESS_KEY_ID="${OTHER_ACCESS}" \
AWS_SECRET_ACCESS_KEY="${OTHER_SECRET}" \
  aws --endpoint-url "${S3_ENDPOINT}" --no-verify-ssl \
  s3api put-object --bucket "${S3_BUCKET}" --key "${KEY}" --body /tmp/s3-tc-052.body
echo "exit=$?"
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| account create | exit `0`, keys printed |
| put to primary | exit **non-zero** (`AccessDenied` or equivalent) |

### Acceptance

Cross-account write to primary bucket is denied.

### Cleanup

```bash
ssh_admin "/usr/lpp/mmfs/bin/mms3 account delete ${OTHER}" || true
ssh_admin "rm -rf -- '${OTHER_PATH}'" || true
rm -f /tmp/s3-tc-052.body
export AWS_ACCESS_KEY_ID="${GOOD_ACCESS:-$AWS_ACCESS_KEY_ID}"
# restore deploy keys if you overwrote them
```

---

## S3-TC-053 — Account scale N

| Field | Value |
|-------|-------|
| **Objective** | Create N accounts each with bucket + put/get |
| **Automated** | `test_account_scale_n` |
| **Default N** | `10` (`S3_ACCOUNT_SCALE_N`) |

### Prerequisites (extra)

```bash
N="${N:-10}"
SCALE_ROOT="${FS_MOUNT}/s3-scale/${RUN_ID}"
ssh_admin "rm -rf -- '${SCALE_ROOT}'"   # ensure fresh
```

### Steps

For each `i` in `0 .. N-1`:

```bash
i=0   # repeat for i=0..N-1
NAME="zyp-sc-${RUN_ID}-${i}"
PATH_I="${SCALE_ROOT}/${NAME}"
UID_I=$((9300 + i))
GID_I=${UID_I}
BKT="sc-bkt-${RUN_ID}-${i}"
BPATH="${PATH_I}/${BKT}"

ssh_admin "/usr/lpp/mmfs/bin/mms3 account delete ${NAME}" 2>/dev/null || true
ssh_admin "rm -rf -- '${PATH_I}'"

CREATE=$(ssh_admin "/usr/lpp/mmfs/bin/mms3 account create ${NAME} --uid ${UID_I} --gid ${GID_I} --newBucketsPath ${PATH_I}")
printf '%s\n' "${CREATE}"
# Parse ACCESS/SECRET from CREATE into ACC_I / SEC_I

ssh_admin "rm -rf -- '${BPATH}'"
ssh_admin "/usr/lpp/mmfs/bin/mms3 bucket create ${BKT} --accountName ${NAME} --filesystemPath ${BPATH}"

printf 'pong' > /tmp/s3-tc-053.body
AWS_ACCESS_KEY_ID="${ACC_I}" AWS_SECRET_ACCESS_KEY="${SEC_I}" \
  aws --endpoint-url "${S3_ENDPOINT}" --no-verify-ssl \
  s3api put-object --bucket "${BKT}" --key "ping-${RUN_ID}" --body /tmp/s3-tc-053.body

AWS_ACCESS_KEY_ID="${ACC_I}" AWS_SECRET_ACCESS_KEY="${SEC_I}" \
  aws --endpoint-url "${S3_ENDPOINT}" --no-verify-ssl \
  s3api get-object --bucket "${BKT}" --key "ping-${RUN_ID}" /tmp/s3-tc-053.got

cmp /tmp/s3-tc-053.body /tmp/s3-tc-053.got && echo "SCALE_${i}_OK"
```

After all creates:

```bash
ssh_admin "/usr/lpp/mmfs/bin/mms3 account list" | tee /tmp/s3-tc-053.list
# Every zyp-sc-${RUN_ID}-* name must appear
```

### Expected result / Validation

| Check | Pass if |
|-------|---------|
| each SCALE_i_OK | printed |
| account list | contains all `zyp-sc-${RUN_ID}-*` names |
| create notes | prefer **no** “directory already exists” (paths were fresh) |

### Acceptance

All N accounts/buckets succeed with put/get; all names listed.

### Cleanup

```bash
for i in $(seq 0 $((N-1))); do
  ssh_admin "/usr/lpp/mmfs/bin/mms3 bucket delete sc-bkt-${RUN_ID}-${i}" 2>/dev/null || true
  ssh_admin "/usr/lpp/mmfs/bin/mms3 account delete zyp-sc-${RUN_ID}-${i}" 2>/dev/null || true
done
ssh_admin "rm -rf -- '${SCALE_ROOT}'" || true
rm -f /tmp/s3-tc-053.body /tmp/s3-tc-053.got /tmp/s3-tc-053.list
```
