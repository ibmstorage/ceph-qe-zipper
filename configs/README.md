# Profiles

`configs/configuration.yaml` holds lab defaults. A deployment context names a profile; it does not copy the VPC or the installer path.

## ibm_cloud

| Field | Required | Meaning |
|-------|----------|---------|
| `credential_profile` | no | Key under `accounts` in credentials.yaml. The lab profile uses `ibm_qe`. |
| `region` | yes | IBM Cloud region. Lab value: `eu-de`. |
| `resource_group` | no | IBM resource group. Lab value: `qe-infra`. |
| `vpc_name` | yes | Existing VPC. Lab value: `vpc-ceph-integration`. |
| `subnet_name` | yes | Existing subnet. Lab value: `sn-ceph-integration-01`. |
| `security_group` | yes | Existing security group. Lab value: `sg-ceph-integration`. |
| `ssh_key_name` | yes | SSH key registered in the VPC. Lab value: `ceph-qe-sa`. |
| `zone` | yes | Availability zone. Empty means use the zone of `subnet_name`. |

## os

| Field | Required | Meaning |
|-------|----------|---------|
| `family` | yes | `rhel` in v1 |
| `package_manager` | yes | `dnf`, `yum`, or `zypper` |
| `major` | yes | OS major version |
| `minor` | no | OS minor version. Lab image is 9.8. |
| `image_name` | yes | VPC custom image name. Lab value: `rhel-98-server-amd64-kvm`. |
| `image_resource_group` | no | Resource group of that image. Lab value: `qe` (not `qe-infra`). |
| `image_region` | no | Region where the image is registered. Lab value: `eu-de`. |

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

## ces

A named profile may be empty. Protocols and `address_count` come from the deployment context.

## Credentials

```yaml
accounts:
  ibm_qe:
    ibmcloud:
      api_key: "<ibm-cloud-api-key>"
      cos_hmac_access_key_id: "<optional-cos-hmac-access-key>"
      cos_hmac_secret_access_key: "<optional-cos-hmac-secret-key>"

scale_installer:
  nfs_server: "<nfs-server>:/export/storage-scale"
  http_url: ""
  # File or folder on the machine that runs ceph-zypper. Used when source is local.
  local_path: "/path/to/scale-installers"
  filename: "Storage_Scale_Advanced-6.0.1.2-x86_64-Linux-install"
```

`nfs_server`, `http_url`, or `local_path` fills the installer location. `--installer-export` overrides it. For `local`, deploy uploads that file to the admin node before `--silent`. A folder with one `Storage_Scale_*-Linux-install` file is used as-is. A folder with several requires `filename` or `--installer-filename`.

Optional `ssh_private_key` is the local path used to SSH into VSIs (must match the VPC key named in the ibm_cloud profile). Default when unset: `~/.ssh/id_rsa`.

Optional `ssh_authorized_keys` is a list of local `.pub` files. After each VSI is up, deploy appends those keys to `/root/.ssh/authorized_keys` on every Scale node and client so your laptop can SSH even when the key is not registered in IBM Cloud. The sibling `<ssh_private_key>.pub` is added automatically when that file exists. CLI `--ssh-public-key` (repeatable) merges with this list.

Copy `credentials.yaml.example` to `credentials.yaml`. The copy is gitignored. Context validation succeeds when the file is absent. Live deploy requires `accounts.ibm_qe.ibmcloud.api_key` and an installer location.
