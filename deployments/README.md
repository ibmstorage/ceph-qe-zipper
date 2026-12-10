# Deployment contexts

A context file is the scenario. Profiles fill in the lab. `ceph-zypper deploy --context <file> --env-name <name>` provisions VSIs, installs Scale, and writes `work/context/<env>/run.yaml`. Pass `--dry-run` to exercise the same path without IBM Cloud or SSH.

## Cluster fields

| Field | Meaning |
|-------|---------|
| `platform` | `scale` |
| `infra` | `ibm_cloud` or `ocpvirt` |
| `infra_profile` | Key under `ibm_cloud` or `ocpvirt` in configuration.yaml |
| `os_profile` | Key under `os` |
| `scale_profile` | Key under `scale` |
| `nodes` | List of node specs |
| `nodes[].id` | Stable id |
| `nodes[].roles` | `quorum`, `manager`, `admin`, `nsd`, `protocol`, `gui` |
| `nodes[].failure_group` | Integer, 1 or greater |
| `nodes[].data_volumes.count` | NSD disks on that node |
| `nodes[].data_volumes.capacity_gb` | Disk size |
| `filesystem.name` | Filesystem name |
| `filesystem.mount` | Absolute mount path |
| `filesystem.nsd_access` | `local` (default; shared-nothing / one node owns each disk) or `shared` (same LUN on primary+secondary → NSD `-s`) |
| `filesystem.data_replicas` | 1 or 2 (data copies across NSDs; independent of `nsd_access`) |
| `filesystem.metadata_replicas` | 1 or 2 |
| `services.ces.protocols` | `nfs`, `smb`, `s3` |
| `services.ces.address_count` | Equal to the number of protocol nodes |
| `services.ces.profile` | Key under `ces` |

Exactly one node must include `admin`.

When either replica count is 2, NSD volumes must sit in at least two failure groups. Set `nsd_access: shared` only when the same physical disk is visible on a secondary server; that mode also requires an NSD partner in another failure group. IBM Cloud VPC contexts use `nsd_access: local`.

NSD guest paths: IBM VPC `/dev/vdb+`; OCP Virt `/dev/vdc+` (root=`vda`, cloud-init=`vdb`).

## Client fields

| Field | Meaning |
|-------|---------|
| `infra` | `ibm_cloud` or `ocpvirt` (must match the cluster) |
| `count` | Number of client VSIs / VMs |
| `os_profile` | Key under `os` |
| `access` | `protocol` (CES NFS/SMB/S3) or `gpfs` (Scale client POSIX). Default `protocol`. |
| `protocols` | For `access: protocol` only — protocols this client will mount. Must be empty for `access: gpfs`. |

Use separate client entries for CES vs GPFS. Never put both access modes on one VSI.

## HA example

```yaml
context:
  clusters:
    scale-1:
      platform: scale
      infra: ibm_cloud
      infra_profile: qe_eu_scale
      os_profile: rhel9-default
      scale_profile: scale-6.0-toolkit
      nodes:
        - id: n1
          instance_profile: bx2-8x32
          roles: [quorum, manager, nsd, protocol]
          failure_group: 1
          data_volumes: { count: 3, capacity_gb: 100 }
        - id: n2
          instance_profile: bx2-8x32
          roles: [quorum, manager, nsd, protocol]
          failure_group: 2
          data_volumes: { count: 3, capacity_gb: 100 }
        - id: n3
          instance_profile: bx2-8x32
          roles: [quorum, manager, nsd, protocol]
          failure_group: 3
          data_volumes: { count: 3, capacity_gb: 100 }
        - id: n4
          instance_profile: bx2-4x16
          roles: [quorum, gui, admin]
      filesystem:
        name: scale_volume
        mount: /ibm/scale_volume
        nsd_access: local
        data_replicas: 2
        metadata_replicas: 2
      services:
        ces:
          profile: ces-default
          protocols: [nfs, smb]
          address_count: 3
  clients:
    client-1:
      infra: ibm_cloud
      count: 1
      os_profile: rhel9-default
      access: protocol
      protocols: [nfs, smb]
    gpfs-client-1:
      infra: ibm_cloud
      count: 1
      os_profile: rhel9-default
      access: gpfs
```

The one-node file `scale-ibm-vpc.yaml` uses replica 1, one protocol node, and `address_count: 1`.

## OCP Virtualization (`scale-ocpvirt-ces.yaml`)

Same four-node CES layout as `scale-ibm-vpc-ces.yaml`, with `infra: ocpvirt`. CES/VIP addresses from Multus NAD `ceph-public` via `ces_ip_pool` on `rdu3_ceph_core` (three VIPs for three protocol nodes); other tenants use `ces_ip_start`. Details (tenants, profiles, defaults): [docs/ocpvirt-scale.md](../docs/ocpvirt-scale.md).

```bash
ceph-zypper deploy \
  --context deployments/infra/scale/scale-ocpvirt-ces.yaml \
  --env-name my-ocp-scale \
  --installer-export /path/to/Storage_Scale_*-Linux-install
```

## Dedicated CES + S3 (`scale-ibm-vpc-ces-s3.yaml`)

NSD/quorum on `n1`–`n3` (no protocol). Admin on `n4`. Protocol-only `p1`–`p2` run **CES S3 only** (NooBaa NSFS; no NFS/SMB) with `address_count: 2`. After deploy, the toolkit creates a lab S3 account/bucket via `mms3` (see `docs/ces-protocols.md`). **No ZGW** unless you add `services.zgw`.

```bash
ceph-zypper deploy \
  --context deployments/infra/scale/scale-ibm-vpc-ces-s3.yaml \
  --env-name scale-s3-01
```

## CES S3 + ZGW (`scale-ibm-vpc-ces-s3-zgw.yaml`)

Same layout as `scale-ibm-vpc-ces-s3.yaml`, plus opt-in ZGW:

```yaml
services:
  ces:
    profile: ces-default
    protocols: [s3]
    address_count: 2
  zgw:
    profile: zgw-default
# p1 roles: [protocol, zgw]
```

Deploy order: Scale → CES S3 → ZGW on `p1` `:8000`. See [docs/zipper-nsfs.md](../docs/zipper-nsfs.md).

```bash
ceph-zypper deploy \
  --context deployments/infra/scale/scale-ibm-vpc-ces-s3-zgw.yaml \
  --env-name scale-s3-zgw-01
```

## OCP Virt

Profiles, tenants, Multus CES VIPs: [docs/ocpvirt-scale.md](../docs/ocpvirt-scale.md).
