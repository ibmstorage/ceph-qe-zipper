# Profiles

`configs/configuration.yaml` holds lab defaults (IBM Cloud, OS, Scale, zipper) and OCP Virt **tenant** profiles. Shared OCP Virt fields live once in sibling [`infra.yaml`](infra.yaml) (`rdu3_defaults`) and are merged at load. A deployment context names a profile; it does not copy the VPC or the installer path.

## ibm_cloud

| Field | Required | Meaning |
|-------|----------|---------|
| `credential_profile` | no | Key under `accounts` in credentials.yaml. The lab profile uses `ibm_qe`. |
| `region` | yes | IBM Cloud region. Lab value: `eu-de`. |
| `resource_group` | no | IBM resource group. Lab value: `qe`. |
| `vpc_name` | yes | Existing VPC. Lab value: `vpc-rgw`. |
| `subnet_name` | yes | Existing subnet. Lab value: `sn-rgw-eu-de-1`. |
| `security_group` | yes | Existing security group. Lab value: `sg-rgw`. |
| `ssh_key_names` | yes* | List of SSH key **names already registered in IBM Cloud**. Every listed key is attached to each VSI at create. Lab default: `[ci-user-rsa-fips]` (matches Casc/Jenkins `vmLoginAccessKey` ← `/secrets/ceph_qe_sa_svc_fips`). |
| `ssh_key_name` | yes* | Singular form still accepted. Prefer `ssh_key_names` when more than one key is needed. |
| `zone` | yes | Availability zone. Empty means use the zone of `subnet_name`. |

\* At least one of `ssh_key_names` or `ssh_key_name` is required. These are IBM Cloud keys, not local file paths.

## os

Lab-specific image profiles live under `os` in `configuration.yaml`. Shared per-major RHSM data lives in [`configs/os/`](os/) as `rhel-9.yaml`, `rhel-10.yaml`, and so on.

| Field | Required | Meaning |
|-------|----------|---------|
| `family` | yes | `rhel` in v1 |
| `package_manager` | yes | `dnf`, `yum`, or `zypper` |
| `major` | yes | OS major version. Selects `configs/os/rhel-<major>.yaml` when `release` is omitted. |
| `release` | no | Catalog id such as `rhel-9` → `configs/os/rhel-9.yaml`. Overrides the default `family-major` name. |
| `minor` | no | OS minor version. Lab image is 9.8. |
| `image_name` | yes | VPC custom image name. Lab value: `rhel-98-server-amd64-kvm`. |
| `image_resource_group` | no | Resource group of that image. Lab value: `qe`. |
| `image_region` | no | Region where the image is registered. Lab value: `eu-de`. |
| `subscription.enabled` | no | When `true`, register each Scale node with `subscription-manager` before `dnf`. Needed for RHEL BYOL images with empty yum repos. |
| `subscription.repos` | no | RHSM repository ids to `--enable`. When omitted and enabled, loaded from `configs/os/<release>.yaml`. |
| `subscription.auto_attach` | no | Run `subscription-manager attach --auto` / `--auto-attach` on username/password register (default `true`). Activation keys usually attach themselves. |

To target another RHEL major: add or edit `configs/os/rhel-<N>.yaml`, add an `os.rhelN-default` profile with that `major` and image, then set `os_profile` in the deployment YAML.

| OS profile | Infra | RHSM |
|------------|-------|------|
| `rhel9-default` | IBM Cloud VPC BYOL image | `subscription.enabled: true` — needs `rhel_subscription` |
| `rhel9-ocpvirt` / `rhel10-ocpvirt` | OCP Virt CDI DataSource | `subscription.enabled: true` — needs `rhel_subscription`. `rhel9-ocpvirt` uses lab `rhel96`. |

RHSM secrets belong in `credentials.yaml` under `rhel_subscription` (`username` + `password`, or `org_id` + `activation_key`). Optional `serverurl` / `baseurl` for stage CDN. Do not put passwords or activation keys in `configuration.yaml`.

## scale

| Field | Required | Meaning |
|-------|----------|---------|
| `version` | yes | Scale release string. Use `dev` when the build is chosen per run |
| `edition` | no | `developer` (default), `data-access`, `data-management`, or `erasure-code` |
| `build` | no | `release` (default) or `dev` |
| `installer_source` | yes | `nfs`, `http`, or `local`. `local` is a file or folder on the machine running `ceph-zypper`. `--installer-source` overrides this. An existing local path passed as `--installer-export` selects `local`. |
| `installer_export` | required for `build: dev` | NFS export, HTTP URL, or a file or folder on this machine |
| `installer_filename` | required for `build: release` | Installer file name |
| `cluster_name_suffix` | yes | Appended to the admin hostname when `cluster_name` is omitted |
| `volume_name` | yes | Default filesystem name |
| `mount` | yes | Default mount point |

## ocpvirt

OpenShift Virtualization (KubeVirt). Shared RDU3 fields are only in [`infra.yaml`](infra.yaml) under `rdu3_defaults`. Tenant profiles in `configuration.yaml` use `extends: rdu3_defaults` and set what differs (`namespace`, `ces_ip_start`, occasional overrides). Nested maps such as `datasources` are deep-merged. Strings may use `{namespace}`, expanded from the resolved tenant `namespace`. Auth token stays in `credentials.yaml`.

Only keys the OCP Virt provider reads are kept (`server`, `namespace`, `storage_class`, `network`, `root_disk_size`, `profile`, `image_name`, `secure_boot`, `datasources`, `ces_ip_start` / `ces_ip_pool`, `access_modes`). Unused fields (e.g. Multus `subnet` CIDR) are omitted.

| Field | Required | Meaning |
|-------|----------|---------|
| `extends` | no | Base profile name to merge (e.g. `rdu3_defaults`) |
| `server` | yes | OpenShift API URL (e.g. `https://10.5.229.33:6443`) |
| `namespace` | yes | Runtime namespace for VMs and DataVolumes |
| `storage_class` | yes | StorageClass for root and data DataVolumes |
| `network` | yes | Multus NAD name, or `default` for pod networking |
| `root_disk_size` | no | Root disk size (default `80Gi`) |
| `profile` | no | Default `VirtualMachineClusterInstancetype` (default `o1.large`) |
| `image_name` | no | CDI image, often `datasource://rhel96` |
| `datasources` | recommended | Map short aliases to full `datasource://ns/name` URLs |
| `ces_ip_start` | yes* | First CES/VIP address on the Multus subnet (sequential) |
| `ces_ip_pool` | yes* | Explicit CES/VIP list (preferred for fixed lab ranges) |
| `secure_boot` | no | EFI Secure Boot (default `false`) |
| `access_modes` | no | PVC access modes (default `ReadWriteOnce`) |

\* One of `ces_ip_start` or `ces_ip_pool` is required on the **resolved** profile (base alone is not selectable).

`rdu3_ceph_core` sets `ces_ip_pool` (three CES/VIP addresses for `address_count: 3`) on Multus NAD `ceph-public`; other shipped tenants use `ces_ip_start`. These are Scale CES service IPs (pinned per protocol node); cloud floating-IP / LB VIP is not automated.

Selectable tenants: `rdu3_ceph_core`, `rdu3_ceph_ci`, `rdu3_ceph_jenkins`. Select with `credentials.yaml` → `ocpvirt.namespace`, CLI `--ocpvirt-namespace`, or context `infra_profile`.

## ces


A named profile may be empty. Protocols and `address_count` come from the deployment context.

## zgw

Profile **overrides** for ZGW / RGW NSFS (code defaults in `library/zgw/config.py`).
**Install is opt-in** via context `services.zgw` + node role `zgw` on a protocol node
(see [docs/zipper-nsfs.md](../docs/zipper-nsfs.md)). Not enabled by a flag here.


| Field | Default (code) | Notes |
|-------|----------------|--------|
| `repo_url` | `https://github.com/ceph/ceph.git` | Ceph source (`rgw-standalone`) |
| `branch` | `rgw-standalone` | Override only what you need in `zgw.zgw-default` |
| `src_dir` | `/root/ceph-nsfs` | On the **protocol** node |
| `port` | `8000` | Beast HTTP listen port; bring-up aborts if busy |
| `ssl_port` | `8443` | Beast HTTPS listen port (lab self-signed cert) |
| `ninja_jobs` | `0` | `0` → `max(1, nproc/2)` on the node |
| `gpfs_root` | empty | Empty → `{filesystem_mount}/rgw-nsfs` |
| `adopt_cfg` | empty | Optional NooBaa config root for adoption (see below) |
| `rgw_user` / `rgw_uid` | `rgwnsfs` / `71000` | Daemon user |

**`adopt_cfg` / CES shared root:** empty = greenfield. For in-place NooBaa→ZGW adoption, point at the live CES S3 config tree on Scale (often under `/ibm/…/ces/s3-config` or similar). Discovery and version gate: [docs/zgw-rgw-nsfs-install.md](../docs/zgw-rgw-nsfs-install.md#adoption-optional--noobaa--zgw) (`mms3` / protocol-node paths). Do not invent an empty adopt directory.

Does **not** build an RPM — clone → cmake → ninja `radosgw` → vstart → re-exec (HTTP+HTTPS) on the protocol node (`git`, `cmake`, `ninja`, `setcap`, `openssl`). Live S3 against ZGW: `-m zipper` (suites under [`tests/s3/zipper_*`](../tests/s3/)); plain `s3 and …` stays NooBaa. Account admin is `radosgw-admin` (`zipper_accounts`); HTTPS is beast `ssl_port` (`zipper_security`). Run.yaml `zgw:` also records `build_dir`, `conf`, `https_endpoint`, `ssl_cert` / `ssl_key`.


## Credentials

```yaml
accounts:
  ibm_qe:
    ibmcloud:
      api_key: "<ibm-cloud-api-key>"
      cos_hmac_access_key_id: "<optional-cos-hmac-access-key>"
      cos_hmac_secret_access_key: "<optional-cos-hmac-secret-key>"

# Required for infra: ocpvirt. No IBM api_key needed.
ocpvirt:
  token: "<openshift-sa-bearer-token>"
  ssl_ca_cert: "~/ocpvirt-ca.crt"
  namespace: "<ocpvirt-profile>"

scale_installer:
  nfs_server: "<nfs-server>:/export/storage-scale"
  http_url: ""
  # File or folder on the machine that runs ceph-zypper. Used when source is local.
  local_path: "/path/to/scale-installers"
  filename: "Storage_Scale_Advanced-6.0.1.2-x86_64-Linux-install"
```

`nfs_server`, `http_url`, or `local_path` fills the installer location. `--installer-export` overrides it. For `local`, deploy uploads that file to the admin node before `--silent`. A folder with one `Storage_Scale_*-Linux-install` file is used as-is. A folder with several requires `filename` or `--installer-filename`.

Optional `ssh_private_key` is the local private key `ceph-zypper` uses for the **first** SSH into new VSIs. It must match **at least one** of the IBM Cloud keys listed in `ssh_key_names` (lab default: `ci-user-rsa-fips`). Default when unset: `~/.ssh/id_rsa`.

Optional `ssh_authorized_keys` is a list of **local** `.pub` files. After each VSI is up (using an IBM Cloud key), deploy appends those lines to `/root/.ssh/authorized_keys` on every Scale node and client. Anyone holding the matching private key can then log in, even if that key was never uploaded to IBM Cloud. The sibling `<ssh_private_key>.pub` is added automatically when that file exists. CLI `--ssh-public-key` (repeatable) merges with this list.

| Source | Where configured | When applied |
|--------|------------------|--------------|
| IBM Cloud VPC keys | `configuration.yaml` → `ssh_key_names` | At VSI create |
| Local `.pub` files | `credentials.yaml` → `ssh_authorized_keys` or `--ssh-public-key` | After first SSH works |

Copy `credentials.yaml.example` to `credentials.yaml`. The copy is gitignored. Context validation succeeds when the file is absent. Live deploy requires `accounts.ibm_qe.ibmcloud.api_key` and an installer location.
