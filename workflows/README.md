# Workflows

| Path | Role |
|------|------|
| `infra/ibm_cloud/provision.py` | Reserved IPs, VSIs, CES pool; `apply_endpoints` fills `ClusterSpec` |
| `infra/ibm_cloud/teardown.py` | Delete instances, volumes, reserved IPs from a provider |
| `scale/bootstrap.py` | OS prereqs, peer SSH, upload a local installer or fetch NFS/HTTP, then silent install |
| `scale/toolkit.py` | Documented `spectrumscale` / `mm*` sequence |

`execute_toolkit` refuses to run until the admin private IP, every hostname, every NSD device, and the CES address list are set. Those values come from provision, not from inventing them here.
