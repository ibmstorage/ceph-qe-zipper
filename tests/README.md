# Tests

| Path | Run by | Needs cloud |
|------|--------|-------------|
| `tests/unit/` | `make test-unit`, pre-commit, CI | no |
| `tests/integration/` | `make test-integration` | no |
| `tests/sanity/` | `ceph-zypper run-tests` | yes, after a live deploy |

Unit tests load the YAML under `deployments/` and `configs/`. They do not read `configs/credentials.yaml`. Deploy unit tests use `FakeCloudProvider` and `RecordingRunner` (`--dry-run`).

`tests/unit/test_scale_verbs.py` locks argv for supported verbs. `tests/unit/test_toolkit.py` locks the HA install sequence. `tests/unit/test_deploy.py` covers provision, dry-run deploy, and teardown.

## Live protocol IO (`run-tests`)

Fixtures (`framework/fixtures/env.py`, `protocol_io.py`) load `work/context/<env>/run.yaml` and SSH with `credentials.yaml` `ssh_private_key`:

| Fixture | Role |
|---------|------|
| `run_manifest` | Deploy output (CES IPs, protocols, clients, scale_clients, mount) |
| `configured_protocols` / `ces_addresses` | From the manifest |
| `client_private_ip` / `admin_private_ip` | Protocol client + admin SSH targets |
| `gpfs_client_private_ip` | Scale client (`access=gpfs`) SSH target |
| `ssh_runner` | `ParamikoRunner` |
| `ensure_nfs_export` | Idempotent file auth (`mmuserauth` userdefined) + `mmnfs export add` when `nfs` is configured |
| `nfs_mount` | Mount a CES IP on the protocol client (try each pool address); umount on teardown |
| `s3_client` / `s3_bucket_name` | CES S3 boto3 client (CES IP fallback) + deploy-time bucket |
| `zipper_info` / `zipper_s3_client` | Zipper/ZGW endpoint from `run.yaml` + `testid` keys |
| `protocol` | Parametrized `nfs`/`smb`; skips if not in the manifest |

Markers `nfs` / `smb` / `s3` are auto-skipped when that protocol is absent from `run.yaml`. Marker `gpfs` skips when `scale_clients` is empty. Marker `zipper` skips when `run.yaml` has no `zipper.endpoint`. NFS sanity writes over the CES export; GPFS sanity writes on the POSIX mount; SMB is skipped until share/auth exist.

CES S3 live suites: `tests/s3/sanity`, `integrity`, `multipart`, `auth`, `accounts` (incl. admin), `policy`, `security` (HTTP+HTTPS), `concurrency`, `versioning`, `lifecycle`, `performance`, `multiprotocol`, `e2e`. Requires `boto3`. Suite README + docstring convention: [tests/s3/README.md](s3/README.md). **Manual TC manuals** (full commands + validation): [docs/s3-test-cases/](../docs/s3-test-cases/README.md). Plan-ID tracker: [docs/s3-test-coverage.md](../docs/s3-test-coverage.md). ces_s3 inventory: [docs/s3-ces-s3-inventory.md](../docs/s3-ces-s3-inventory.md).

Zipper / ZGW S3 (parity with CES NooBaa suites, against GPFS-client `:8000`):

- All Zipper S3: `-m zipper` → `tests/s3/zipper_*`
- Per suite: `-m zipper_sanity`, `zipper_e2e`, `zipper_accounts`, `zipper_security`, …
- Accounts: `radosgw-admin` + identity bind; security: HTTP `:8000` + HTTPS `:8443`
- Plain `s3 and …` markers stay NooBaa/CES

Idempotency: object keys come from the per-test `s3_object_key` UUID fixture; tests delete objects in `finally`. Account/bucket under test are deploy-time names from `run.yaml` (`s3_account_name` / `s3_bucket_name`), not literals in the suites. Ephemeral accounts use a UUID run id under `/s3-acc/`, `/s3-scale/`, or `/s3-iso-`; suites call `ensure_fresh_ephemeral_s3_path` (so `mms3` owns mkdir/chown — no "directory already exists" note), delete account/bucket in `finally`, then `rm -rf` the run tree. Session fixture `ensure_s3_bucket_writable` chowns the **deploy** bucket FS path to the account uid/gid before credentials are fetched (avoids PutObject AccessDenied on older root-owned dirs).

```bash
ceph-zypper run-tests \
  --context deployments/infra/scale/scale-ibm-vpc-ces.yaml \
  --env-name test-scale-003 \
  -m "sanity and nfs"

# After deploy of scale-ibm-vpc-ces-s3.yaml:
ceph-zypper run-tests \
  --context deployments/infra/scale/scale-ibm-vpc-ces-s3.yaml \
  --env-name scale-s3-01 \
  -m "s3 and (sanity or e2e)"

# Zipper/ZGW S3 (all suites that map from NooBaa):
ceph-zypper run-tests \
  --context deployments/infra/scale/scale-ocpvirt-ces.yaml \
  --env-name anrao-zgw-scale \
  -m zipper
```
