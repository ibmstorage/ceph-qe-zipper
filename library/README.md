# Library

| Path | Role |
|------|------|
| `scale/spectrumscale.py` | Installation-toolkit verbs |
| `scale/paths.py` | Absolute `spectrumscale` / `mm*` paths after install (no bare-name fallback) |
| `scale/mm.py` | `mmlscluster`, `mmchfs` / `mmrestripefs` / `mmlsfs` (replicas), `mmces` (service list/`-a`/enable/disable; address list/move/policy), `mmnfs`, `mmuserauth` |
| `scale/mms3.py` | CES S3 `mms3` account/bucket/config (create/update/delete/list, backup/restore; `config change` defaults to `--force`) + key parse; mutating verbs raise on soft-fail stdout despite SSH exit 0 |
| `s3/client.py` | boto3 helpers (objects, Range GET, delimited list, tagging, multipart, policy, versioning, lifecycle, SHA-256) for CES endpoints; INFO log for each S3 API helper call |
| `os/prereqs.py` | Prerequisite package names for a kernel release |
| `ibmcloud/provider.py` | `CloudProvider` protocol |
| `ibmcloud/vpc_api.py` | Live IBM VPC create (VNI) / wait-delete; CES secondary bind + IP spoofing |
| `ibmcloud/fake.py` | In-memory provider for unit tests and `--dry-run` |
| `zgw/config.py` | ZGW (RGW NSFS) bring-up profile load (`port`, `ssl_port`, …) |
| `zgw/script.py` | Render remote source-build + daemon bash script (HTTP+HTTPS, nproc/2, port checks) |
| `zgw/admin.py` | `radosgw-admin` user/key helpers; NSFS identity bind with testid keys; CreateBucket as the bound user (not testid) |
| `zgw/testid_defaults.py` | Public vstart ``testid`` lab fixture keys (assembled; not product secrets) |
| `ocpvirt/api.py` | Live OCP Virt (KubeVirt); Multus CES; non-link-local IPv4 for SSH; NSD `/dev/vdc+` |
| `ocpvirt/vm_cr.py` | VirtualMachine / DataVolume CR builders |
| `ocpvirt/credentials.py` | Resolve SA token / CA / profile (`ocpvirt.namespace`) from credentials.yaml |

Add a verb by adding a method that builds one argv list and a unit test that asserts that list. Do not add a method that accepts arbitrary flags.

`UnsupportedScaleCommand` is raised for an unknown protocol, NSD usage, or mm action. `RecordingRunner` raises `TypeError` if the command is a string rather than an argv list.
