# Zipper (RGW NSFS / ZGW) bring-up

Zipper / ZGW is enabled through two paths:
1. **Greenfield perspective**: Automatically enabled during `ceph-zypper deploy` when `zipper.default.enabled: true` (default) and a GPFS client (`access: gpfs`) exists.
2. **Brownfield / Upgrade perspective**: Enabled programmatically from test cases or upgrade fixtures (`workflows.zipper.bringup.bringup_zipper_on_gpfs_client`), avoiding separate ad-hoc CLI commands.

Same zipper path for **IBM Cloud** and **OCP Virt** (`run.yaml` `scale_clients`). Source-build only (clone → cmake → ninja `radosgw`/`radosgw-admin`/`ceph-conf` → vstart → re-exec). **No RPM**.

CES protocol nodes stay for NFS/SMB/S3 (NooBaa). Zipper listens on the **GPFS client** IP `:8000` with a local GPFS mount for NSFS.


## Prerequisites

1. Context with an `access: gpfs` client — shipped examples:
   - IBM Cloud: `deployments/infra/scale/scale-ibm-vpc-ces.yaml` (or `scale-ibm-vpc-ces-s3.yaml`)
   - OCP Virt: `deployments/infra/scale/scale-ocpvirt-ces.yaml` (requires OCP Virt infra support)
2. GPFS client is RHSM-registered and joined (Scale deploy does this). Bring-up installs `git` / `cmake` / `ninja-build` / `libcap` / `liburing-devel` if missing, then runs Ceph `install-deps.sh`.

Zipper does **not** branch on `infra:` — it uses `run.yaml` `scale_clients` after deploy on either cloud.

## Deploy (install zipper)

IBM Cloud:

```bash
ceph-zypper deploy \
  --context deployments/infra/scale/scale-ibm-vpc-ces.yaml \
  --env-name my-run \
  --installer-export /path/to/Storage_Scale_*-Linux-install
# … Scale + CES + GPFS client join, then zipper on first GPFS client :8000
```

OCP Virt (same zipper step once the cluster is up):

```bash
ceph-zypper deploy \
  --context deployments/infra/scale/scale-ocpvirt-ces.yaml \
  --env-name my-run \
  --installer-export /path/to/Storage_Scale_*-Linux-install
```

Skip zipper during deploy: set `zipper.default.enabled: false` in `configs/configuration.yaml` (deploy still builds the cluster).

## Brownfield / Upgrade / Test cases

For brownfield clusters, upgrade tests, or test suites enabling ZGW post-deploy, invoke `bringup_zipper_on_gpfs_client` from the test case or fixture:

```python
from workflows.zipper.bringup import bringup_zipper_on_gpfs_client

info = bringup_zipper_on_gpfs_client(
    env_name=env_name,
    work_dir=work_dir,
    runner=ssh_runner,
)
```

Defaults: `zipper.default` in [`configs/configuration.yaml`](../configs/configuration.yaml) — **`ceph/ceph` / `rgw-standalone`** (see [zgw-rgw-nsfs-install.md](zgw-rgw-nsfs-install.md)). Empty `gpfs_root` → `{filesystem_mount}/rgw-nsfs`. Default `ninja_jobs: 1` (≈8 GiB GPFS clients OOM at `-j2`); incomplete builds resume, and a 4 GiB swapfile is enabled if the guest has no swap. Build under `/root/...` gets `a+rx` on parents so `runuser` as `rgwnsfs` can exec the daemon; LMDB/userdb under `$BUILD/dev` are chowned to `rgwnsfs`.

On success, `run.yaml` has `zipper:` (`host`, `node_name`, `placement: gpfs-client`, `endpoint`, …). Log: `/tmp/rgw-nsfs-<port>.log` on that GPFS client.

Manual lab guide (protocol-node recommendation + overrides): [zgw-rgw-nsfs-install.md](zgw-rgw-nsfs-install.md). Automated deploy still targets the **GPFS client**.
