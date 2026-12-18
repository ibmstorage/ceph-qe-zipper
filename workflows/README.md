# Workflows

| Path | Role |
|------|------|
| `infra/ibm_cloud/provision.py` | Reserved IPs, VSIs, CES pool; bind CES IPs as VPC secondaries; `apply_endpoints` fills `ClusterSpec` |
| `infra/ibm_cloud/teardown.py` | Delete instances, wait until gone, then retry volumes / reserved IPs |
| `scale/bootstrap.py` | OS prereqs during deploy; calls subscription + admin peer SSH, then stages silent installer |
| `scale/subscription.py` | RHSM register / repos enable (retries + validation) inside `prepare_nodes` |
| `scale/peer_ssh.py` | Full-mesh root SSH (`ensure_mesh_ssh` / `ensure_mesh_ssh_for_cluster`) inside `prepare_nodes`; verify capped at 8 workers with 5×/5s retry for transient sshd resets |
| `scale/hosts.py` | CES pool `/etc/hosts` lines (`ces-ip-N`); applied on Scale nodes during mesh and on clients in deploy |
| `scale/toolkit.py` | Documented `spectrumscale` / `mm*` sequence; after deploy pins CES IPs then applies FS replicas via `mmchfs` / `mmrestripefs` |
| `scale/ces_enable_recover.py` | On CES `mmfsEnvLock` during deploy: classify error, wait locks, retry `mmces service enable` (3× / 30s) |
| `scale/ces_address_pin.py` | After deploy: `mmces address move` each pool IP onto `protocol_nodes[i]` + `address policy node-affinity` (VPC static bind) |
| `scale/ces_s3_setup.py` | When `s3` enabled: `mms3 config change ALLOW_HTTP=true --force`, chown deploy bucket dirs, idempotent `mms3` account + bucket; helpers `ensure_fresh_ephemeral_s3_path` (rm leaf + `mkdir -p` parent) / `remove_ephemeral_s3_tree` / `recreate_deploy_s3_bucket` for UUID-scoped live suites; non-secret `s3` metadata on `spec.resolved` |
| `scale/gpfs_client.py` | Join `access: gpfs` VSIs after toolkit; `mmount` for POSIX tests |
| `zgw/bringup.py` | Greenfield: end of `deploy` when context has `services.zgw`. Brownfield/upgrade: call from tests/fixtures (no separate CLI) |

`execute_toolkit` refuses to run until the admin private IP, every hostname, every NSD device, and the CES address list are set. Those values come from provision, not from inventing them here.
