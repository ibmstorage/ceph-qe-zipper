# Workflows

| Path | Role |
|------|------|
| `infra/ibm_cloud/provision.py` | Reserved IPs, VSIs, CES pool; bind CES IPs as VPC secondaries; `apply_endpoints` fills `ClusterSpec` |
| `infra/ibm_cloud/teardown.py` | Delete instances, wait until gone, then retry volumes / reserved IPs |
| `scale/bootstrap.py` | OS prereqs during deploy; calls subscription + admin peer SSH, then stages silent installer |
| `scale/subscription.py` | RHSM register / repos enable (retries + validation) inside `prepare_nodes` |
| `scale/peer_ssh.py` | Full-mesh root SSH (`ensure_mesh_ssh` / `ensure_mesh_ssh_for_cluster`) inside `prepare_nodes` |
| `scale/hosts.py` | CES pool `/etc/hosts` lines (`ces-ip-N`); applied on Scale nodes during mesh and on clients in deploy |
| `scale/toolkit.py` | Documented `spectrumscale` / `mm*` sequence; after deploy applies FS replicas via `mmchfs` / `mmrestripefs` |
| `scale/ces_enable_recover.py` | On CES `mmfsEnvLock` during deploy: classify error, wait locks, retry `mmces service enable` (3× / 30s) |
| `scale/gpfs_client.py` | Join `access: gpfs` VSIs after toolkit; `mmount` for POSIX tests |

`execute_toolkit` refuses to run until the admin private IP, every hostname, every NSD device, and the CES address list are set. Those values come from provision, not from inventing them here.
