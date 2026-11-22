# IBM Storage Scale

IBM Storage Scale is a clustered parallel file system. It was IBM General Parallel File System (GPFS), then IBM Spectrum Scale. Many servers share one namespace. Files are striped across disks, and many clients can read and write the same file system at the same time.

A cluster has quorum nodes, manager nodes, and NSD (Network Shared Disk) servers. Disks belong to failure groups. When replication is set to 2, Scale keeps a second copy of a block in a different failure group, so one server or one disk group can fail and the file system stays available. Protocol nodes run Cluster Export Services (CES). A CES address can move to another protocol node.

This framework installs that cluster on IBM Cloud VSIs and tests the protocols CES exports.

## Offerings

IBM sells Storage Scale as editions. The installer file name follows the edition. The toolkit verbs in this repository are the same for each edition. The edition changes the license and which features you are entitled to run.

| Edition | What it is for |
|---------|----------------|
| **Developer Edition** | Non-production install for development and test. The package name looks like `Storage_Scale_Developer-<version>-x86_64-Linux-install`. The shipped profile `scale-6.0-toolkit` uses this package. |
| **Data Access Edition** | Client access to a Storage Scale file system. Use it where machines need to mount Scale and do not provide the full server feature set. |
| **Data Management Edition** | The server edition. It adds data management on top of the file system: filesets, snapshots, information lifecycle management, encryption, active file management (AFM), and CES protocols (NFS, SMB, S3, and HDFS). A cluster that exports protocols is a Data Management cluster in production. |
| **Erasure Code Edition** | Scale software erasure coding on storage-rich servers (GPFS Native RAID). Disks are inside the Scale nodes. This framework's NSD layout is shared data volumes on IBM Cloud, which is the Data Management / Developer model, not Erasure Code Edition. |

Two related products consume a Scale cluster and are not editions of the file system itself:

- **IBM Storage Scale System** is the appliance hardware (the former Elastic Storage Server).
- **IBM Storage Scale Container Native**, through the Scale CSI driver, creates Kubernetes or OpenShift volumes from a Scale file system.

Set `edition` on the scale profile to `developer`, `data-access`, `data-management`, or `erasure-code`. The field records which package you intend to install. It does not change the `spectrumscale` command sequence.

## How a cluster is consumed

Applications do not talk to NSD disks. They use one of these access paths.

| Access | Who uses it | How |
|--------|-------------|-----|
| **POSIX** | Processes on a Scale node | The GPFS kernel module mounts the file system, for example `/ibm/scale_volume`. Reads and writes are normal files. |
| **NFS** | Linux and UNIX clients that are not Scale nodes | CES exports the file system. The client mounts `ces-address:/ibm/scale_volume`. |
| **SMB** | Windows and other SMB clients | CES presents a share on the CES address. |
| **S3** | Applications that use the S3 API | CES S3 (NooBaa NSFS on protocol nodes) serves buckets backed by the file system; managed with `mms3`. |
| **HDFS** | Hadoop and Spark jobs | CES HDFS lets those jobs use the Scale file system as their store. |
| **Kubernetes / OpenShift** | Pods | The Scale CSI driver creates a persistent volume from a fileset or a directory in the file system. |
| **Remote mount** | Another Scale cluster | The owning cluster authorizes the remote cluster, which then mounts the file system. |
| **AFM** | A cache cluster | Active File Management keeps a cache of a home file system, including across a wide-area link. |

This repository exercises two consume paths on **separate** VSIs:

- **CES protocol client** (`clients.*.access: protocol`) — mounts NFS/SMB at a CES address (not a node primary IP).
- **Scale client** (`clients.*.access: gpfs`) — joins the cluster and uses the GPFS POSIX mount.

Do not NFS-mount the same filesystem from a host that already has it via GPFS.

## Release builds and dev builds

A **release** profile pins `installer_filename` to one package, such as Developer Edition 6.0.2. The location of that file can be an NFS export, an HTTP URL, or a file or folder already on the machine that runs `ceph-zypper`. A local path is uploaded to the admin node. When the folder contains a single `Storage_Scale_*-Linux-install` file, that file is the one uploaded.

A **dev** profile is the same installer shape (`--silent`, then the toolkit) with a build that is not pinned in git. Nightly and other internal builds are selected by location. `build: dev` is rejected until a location is set, so a run cannot silently fall back to the release package.

The topology YAML stays the same. Point deploy at the dev profile and the build you want:

```bash
ceph-zypper deploy \
  --context deployments/infra/scale/scale-ibm-vpc-ces.yaml \
  --env-name my-dev \
  --scale-profile scale-6.0-dev \
  --installer-export nfs.lab.example:/export/scale-dev \
  --installer-filename Storage_Scale_Developer-6.0.2.0-dev.install
```

The same location can live in `configs/credentials.yaml` under `scale_installer` (`nfs_server`, `http_url`, or `local_path`, plus `filename`). A CLI flag wins over that file, and that file wins over the profile.

`scale-6.0-dev` in `configs/configuration.yaml` is Developer Edition, `build: dev`, with an empty location so the value is chosen per run.
