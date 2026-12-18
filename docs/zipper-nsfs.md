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
# Scale + CES S3, then ZGW on p1 :8000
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
(repo/branch/port/`ninja_jobs`/`gpfs_root`/`adopt_cfg`). `ninja_jobs: 0` →
`max(1, nproc/2)` on the target. Empty `gpfs_root` → `{filesystem_mount}/rgw-nsfs`.

Bring-up refuses a busy TCP listen port before the source build and again before
bind. Submodules `arrow` / `breakpad` / `lss` are skipped; `WITH_MGR=OFF`.

On success, `run.yaml` has `zgw:` (`host`, `placement: protocol`, `endpoint`, …).
Log: `/tmp/rgw-nsfs-<port>.log` on that protocol node.

Manual lab guide: [zgw-rgw-nsfs-install.md](zgw-rgw-nsfs-install.md).
OCP Virt tenants/VIP: [ocpvirt-scale.md](ocpvirt-scale.md).
