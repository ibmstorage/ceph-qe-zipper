# ZGW (RGW NSFS / Zipper) bring-up

ZGW is **opt-in** via context `services.zgw` (not enabled by default). It lands on
**CES protocol nodes** that also list role `zgw` (same class of nodes as NooBaa),
not on `access: gpfs` clients.

1. **Greenfield:** `ceph-zypper deploy` with a context that includes `services.zgw`
   and `roles: [protocol, zgw]` on at least one protocol node. Order: Scale → CES
   (if configured) → ZGW bring-up on that protocol node.
2. **Brownfield / upgrade:** call `workflows.zgw.bringup.bringup_zgw_on_protocol_node`
   from a test/fixture after `run.yaml` exists (no separate CLI).

Source-build only (clone → cmake → ninja → vstart → re-exec). **No RPM**.

## Context shape

```yaml
services:
  ces:
    profile: ces-default
    protocols: [s3]
    address_count: 2
  zgw:
    profile: zgw-default   # merges over library/zgw/config.py defaults
nodes:
  - id: p1
    roles: [protocol, zgw]
```

Shipped example: [`deployments/infra/scale/scale-ibm-vpc-ces-s3-zgw.yaml`](../deployments/infra/scale/scale-ibm-vpc-ces-s3-zgw.yaml).
Contexts without `services.zgw` never install ZGW.

## Deploy

```bash
ceph-zypper deploy \
  --context deployments/infra/scale/scale-ibm-vpc-ces-s3-zgw.yaml \
  --env-name my-run \
  --installer-export /path/to/Storage_Scale_*-Linux-install
# Scale + CES S3, then ZGW on p1 :8000/:8443
```

Omit `services.zgw` (e.g. `scale-ibm-vpc-ces.yaml`) for Scale/CES only.

## Brownfield

```python
from workflows.zgw.bringup import bringup_zgw_on_protocol_node

info = bringup_zgw_on_protocol_node(
    env_name=env_name,
    work_dir=work_dir,
    runner=ssh_runner,
)
```

## Profile overrides

Code defaults live in [`library/zgw/config.py`](../library/zgw/config.py). Optional
overrides: `zgw.zgw-default` in [`configs/configuration.yaml`](../configs/configuration.yaml)
(repo/branch/port/`ssl_port`/`ninja_jobs`/`gpfs_root`/`adopt_cfg`). `ninja_jobs: 0` →
`max(1, nproc/2)` on the target. Empty `gpfs_root` → `{filesystem_mount}/rgw-nsfs`.

Bring-up refuses a busy TCP listen port (HTTP and HTTPS) before the source build and again before
bind. Submodules `arrow` / `breakpad` / `lss` are skipped; `WITH_MGR=OFF`.

On success, `run.yaml` has `zgw:` (`host`, `placement: protocol`, `endpoint`, `https_endpoint`,
`ssl_port`, `build_dir`, `conf`, `testid` keys, `bucket_name: zgw-testid`, `gpfs_root`, …). Bring-up
binds POSIX identity for `testid` (CreateBucket) and dual-listens HTTP + HTTPS
(self-signed certs under `/tmp/zgw-lab.{crt,key}` so `rgwnsfs` can read them when
`$BUILD` is under `/root`).
Log: `/tmp/rgw-nsfs-<port>.log` on that protocol node.

Object data for multiprotocol checks is under `{gpfs_root}/root/<bucket>/` (NSFS base), not
`{gpfs_root}/<bucket>/`. Ephemeral account tests bind identity with `testid` (nsfs cap) then
**CreateBucket with the new user’s keys** so the directory is owned by that POSIX uid — creating
the bucket as `testid` leaves PutObject `AccessDenied` for the ephemeral user.

### Live S3 suites (parity with CES NooBaa)

Plain `-m "s3 and …"` still targets **NooBaa**. For Zipper/ZGW use **`-m zipper`**
(all Zipper S3 suites) or a per-suite marker:

```bash
ceph-zypper run-tests \
  --context deployments/infra/scale/scale-ibm-vpc-ces-s3-zgw.yaml \
  --env-name my-run \
  -m zipper
```

| Marker | Suite |
|--------|--------|
| `zipper` | all Zipper S3 packages under [`tests/s3/zipper_*`](../tests/s3/) |
| `zipper_sanity` | P0 IO |
| `zipper_e2e` | customer-like e2e |
| `zipper_integrity` / `_multipart` / `_concurrency` / `_lifecycle` / `_performance` / `_versioning` / `_policy` / `_auth` / `_security` / `_multiprotocol` | same TCs as CES |
| `zipper_accounts` | account admin via `radosgw-admin` + NSFS identity bind (parity with CES `mms3`) |
| `zipper_security` | HTTP `:8000` + HTTPS `:8443` (lab self-signed; `verify_ssl=False`) |

Manual lab guide: [zgw-rgw-nsfs-install.md](zgw-rgw-nsfs-install.md).
OCP Virt tenants/VIP: [ocpvirt-scale.md](ocpvirt-scale.md).
