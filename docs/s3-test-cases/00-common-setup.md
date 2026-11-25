# Common lab setup (required before any manual TC)

Complete this once per session. Every suite file assumes these variables exist.

**Next (required):** [00b-scale-cluster-validation.md](00b-scale-cluster-validation.md) — client vs Scale dual-plane checks (`mms3`, FS hash, ownership). Do not treat client-only API success as a full pass.

---

## 1. Prerequisites (cluster)

| Item | Requirement |
|------|-------------|
| Deploy | `ceph-zypper deploy --context deployments/infra/scale/scale-ibm-vpc-ces-s3.yaml --env-name <env>` finished |
| Inventory | `work/context/<env>/run.yaml` present with `s3:` block |
| Nodes | Scale admin SSH (example `10.243.36.93`); CES protocol IP (example `10.243.36.98`) |
| Tools on workstation | `ssh`, `aws` CLI v2 (or v1), `sha256sum` / `shasum`, optional `python3` + `boto3` |
| Tools on admin | `/usr/lpp/mmfs/bin/mms3` |

Default deploy resources (unless your context overrides them):

| Resource | Default |
|----------|---------|
| Account | `zypper-s3` |
| Bucket | `zypper-test` |
| uid:gid | `9101:9101` |
| Buckets path | `{filesystem.mount}/s3` (often `/ibm/scale_volume/s3`) |
| Bucket FS path | `{buckets_path}/zypper-test` |
| HTTP | `http://<ces-ip>:6001` (`ALLOW_HTTP=true`) |
| HTTPS | `https://<ces-ip>:6443` |

Read actual values:

```bash
# From the machine that has the zypper checkout / work tree
ENV_NAME=<env>   # e.g. test-scale-s3-006
RUN_YAML=work/context/${ENV_NAME}/run.yaml
grep -A40 '^s3:' "${RUN_YAML}" || true
# Note: ces addresses, admin IP, filesystem.mount from the same run.yaml
```

---

## 2. Export session variables

Replace placeholders with values from `run.yaml` / your lab.

```bash
export ADMIN_IP=10.243.36.93          # Scale admin private IP
export CES_IP=10.243.36.98            # One CES / protocol address
export FS_MOUNT=/ibm/scale_volume     # filesystem.mount
export S3_ACCOUNT=zypper-s3
export S3_BUCKET=zypper-test
export S3_UID=9101
export S3_GID=9101
export S3_BUCKETS_PATH="${FS_MOUNT}/s3"
export S3_BUCKET_FS_PATH="${S3_BUCKETS_PATH}/${S3_BUCKET}"
export S3_HTTP_ENDPOINT="http://${CES_IP}:6001"
export S3_HTTPS_ENDPOINT="https://${CES_IP}:6443"
export S3_ENDPOINT="${S3_HTTP_ENDPOINT}"   # default for most TCs
export KEY="manual-$(date +%s)-$$"         # unique object key per TC run
```

SSH helper (passwordless root/key already configured by deploy):

```bash
ssh_admin() { ssh -o StrictHostKeyChecking=no "root@${ADMIN_IP}" "$@"; }
```

---

## 3. Fetch access keys (`mms3`)

```bash
ssh_admin "/usr/lpp/mmfs/bin/mms3 account list ${S3_ACCOUNT}"
```

**Expected:** table with `Name`, `New Buckets Path`, `Uid`, `Gid`, `Access Key`, `Secret Key`.
Row for `${S3_ACCOUNT}` must show uid/gid matching deploy and path `${S3_BUCKETS_PATH}`.

```bash
# Copy keys from the list output (do not commit them)
export AWS_ACCESS_KEY_ID='<access-key-from-mms3>'
export AWS_SECRET_ACCESS_KEY='<secret-key-from-mms3>'
export AWS_DEFAULT_REGION=us-east-1
```

**Validation:** both env vars non-empty; access key length ≥ 16; secret ≥ 20.

---

## 4. AWS CLI aliases (path-style)

CES S3 requires path-style addressing.

```bash
# HTTP (default)
aws_s3() {
  aws --endpoint-url "${S3_ENDPOINT}" --no-verify-ssl "$@"
}

# Force path-style (awscli v2)
export AWS_S3_FORCE_PATH_STYLE=true

# Convenience wrappers
s3api() { aws_s3 s3api "$@"; }
s3()    { aws_s3 s3 "$@"; }
```

HTTPS session (transport TCs):

```bash
# export S3_ENDPOINT="${S3_HTTPS_ENDPOINT}"
# keep --no-verify-ssl for lab self-signed certs
```

Smoke check:

```bash
s3api list-buckets
```

**Expected:** JSON with `Buckets` array (may include `zypper-test`). Exit code `0`.

---

## 5. Ensure bucket FS ownership (NSFS writes)

Root-owned bucket dirs cause `PutObject` → `AccessDenied` while List/Head still work.

```bash
ssh_admin "mkdir -p ${S3_BUCKETS_PATH} ${S3_BUCKET_FS_PATH}"
ssh_admin "chown -R ${S3_UID}:${S3_GID} ${S3_BUCKETS_PATH}"
ssh_admin "chmod 2770 ${S3_BUCKETS_PATH} ${S3_BUCKET_FS_PATH}"
ssh_admin "ls -ld ${S3_BUCKETS_PATH} ${S3_BUCKET_FS_PATH}"
```

**Expected:** both paths owned by `${S3_UID}:${S3_GID}` (e.g. `9101:9101`), mode includes `rwx` for owner/group (often `drwxrws---`).

---

## 6. Automated equivalent (optional)

```bash
cd /path/to/ceph-qe-zypper
ceph-zypper run-tests \
  --context deployments/infra/scale/scale-ibm-vpc-ces-s3.yaml \
  --env-name "${ENV_NAME}" \
  --suite tests/s3 \
  -m s3 -s
```

P0 subset:

```bash
-m "s3 and (sanity or integrity or e2e or security)"
```

---

## 7. Global cleanup / safety rules

| Rule | Detail |
|------|--------|
| Unique keys | Always use a fresh `$KEY` (or `$KEY-<suffix>`) so runs are idempotent |
| Shared bucket | Prefer deleting only keys you created; do not wipe unrelated objects |
| Ephemeral accounts | Only under `${FS_MOUNT}/s3-acc/`, `…/s3-scale/`, `…/s3-iso-`; never `rm -rf` `${S3_BUCKETS_PATH}`. Ensure parent dirs exist (`mkdir -p …/s3-acc`) but leave the leaf for `mms3` to create |
| Policies | If a Deny policy locks the bucket, delete it before other TCs (see [08-policy.md](08-policy.md)). Live runs auto-recreate `zypper-test` when PutObject stays AccessDenied |
| Secrets | Do not paste real keys into git / tickets |

Restore default HTTP endpoint after HTTPS TCs:

```bash
export S3_ENDPOINT="${S3_HTTP_ENDPOINT}"
```

---

## 8. Pass / fail vocabulary used in suite files

| Term | Meaning |
|------|---------|
| **Expected result** | What the command should print or return |
| **Validation** | Exact check you must perform |
| **Acceptance** | Overall TC pass criteria |
| **Gated / skip** | If API returns `AccessDenied` / `NotImplemented` / `MethodNotAllowed`, record as **SKIP** (supported for that release), not FAIL |
| **Cleanup** | Mandatory after the TC, even on failure |
