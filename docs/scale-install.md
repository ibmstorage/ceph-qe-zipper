# Scale install sequence

The installer is the IBM Storage Scale self-extracting package, run with `--silent`. A release profile names that file. A dev profile uses the same command and a location you pass in for the build under test. See [storage-scale.md](storage-scale.md) for editions and for the deploy command.

Each SSH session is independent: a `PATH` export does **not** carry to the next CLI call. After silent install, `library.scale.paths.resolve_spectrumscale` finds the absolute toolkit binary (for example `/usr/lpp/mmfs/6.0.1.2/ansible-toolkit/spectrumscale`) and every `spectrumscale` argv uses that path. After `spectrumscale deploy`, the final cluster query resolves `/usr/lpp/mmfs/bin/mmlscluster` (Scale 6.x; `mmgetcluster` only if `mmlscluster` is absent). Do not resolve mm binaries before packages are installed — the bin directory is empty then.

Deploy order (maps to Install_IBM_Scale.md):

1. `workflows/infra/ibm_cloud/provision.py` — reserved IPs, VSIs (VNI + IP spoofing), data volumes, CES pool addresses; bind each CES IP as a VPC secondary on the protocol node VNI
2. `workflows/scale/bootstrap.py` `prepare_nodes` — **step 3** OS prereqs on every node + peer SSH from admin
3. `workflows/scale/bootstrap.py` `stage_installer` — **step 4** silent installer on admin, then resolve toolkit path
4. `workflows/scale/toolkit.py` — **step 5+** installation-toolkit verbs below (absolute binary, no PATH)
5. `framework/context/run_manifest.py` — write `work/context/<env>/run.yaml`

`workflows/scale/toolkit.py` calls these verbs, in order, after endpoints exist:

1. `spectrumscale setup -s <admin private ip> --storesecret`
2. `spectrumscale node add` once per node, with role flags from the spec
3. `spectrumscale config protocols -e <comma-separated CES addresses>`
4. `spectrumscale config gpfs -c <cluster name>`
5. `spectrumscale nsd add -p <primary> [-s <secondary>] -u dataAndMetadata -fs <fs> -fg <group> <device>` — `-s` only when `filesystem.nsd_access: shared`; VPC `local` is primary-only (skips if the toolkit reports the device NSD already exists — continue-deploy)
6. `spectrumscale config protocols -f <fs> -m <mount>`
7. `spectrumscale enable` for each configured protocol (`nfs`, `smb`, `s3`)
8. `spectrumscale callhome disable`
9. `spectrumscale config perfmon -r on`
10. `spectrumscale install --precheck` then `spectrumscale install`
11. `spectrumscale deploy --precheck` then `spectrumscale deploy` (creates the filesystem; toolkit default replicas are usually 1)
12. If deploy fails during `mmces service enable` because of `mmfsEnvLock` / “Failed to obtain the local environment update lock”: verify `mmlscluster`, wait for the lock (`mmcommon showlocks`), then retry `mmces service enable <PROTO>` for each missing protocol from `mmces service list -a` — **3 attempts**, **30s** apart (lock poll up to ~60s before each attempt). Other deploy failures are not retried.
13. Pin CES pool IPs to `protocol_nodes[i]` (`mmces address move --ces-ip … --ces-node …`) to match VPC secondary binds, then `mmces address policy node-affinity` (see `workflows/scale/ces_address_pin.py`)
14. When `s3` is in `ces.protocols`: `mms3 account create` + `mms3 bucket create` for the lab account/bucket (`workflows/scale/ces_s3_setup.py`; CES S3 / NooBaa)
15. When context `data_replicas` / `metadata_replicas` are greater than 1: `mmchfs <fs> -r <data> -m <metadata>` then `mmrestripefs <fs> -R`, verified with `mmlsfs <fs> -r -R -m -M`
16. `nsd list`, `filesystem list`, `config gpfs --list`, then resolve + run `mmlscluster`

Replica counts are checked in the context loader. A value of 2 requires NSD volumes in at least two failure groups. After deploy, those counts are applied with `mmchfs` / `mmrestripefs` (max replicas come from FS create, typically 2). NSD secondary servers are controlled by `filesystem.nsd_access` (`local` vs `shared`), not by replica count.

CES pool addresses from provision are written into `/etc/hosts` on every Scale node (as `ces-ip-1`, `ces-ip-2`, …) during mesh SSH setup, and on protocol client VSIs after provision. That lets `mmces address add` resolve export IPs during `spectrumscale deploy` and lets clients resolve the same names for mounts. VPC secondary bind makes those CES IPs reachable on the fabric.

After the toolkit finishes, `workflows/scale/gpfs_client.py` joins any `access: gpfs` client VSIs (prereqs, mesh SSH, `spectrumscale node add`, install/deploy, `mmount`).

These steps are not part of the sequence: CES address discovery by ping, a file-backed NSD, `--skip-broken` package installs, replacing `gpfs.nfs-ganesha` from a custom URL, disabling SELinux or firewalld, and editing Ganesha configuration by line number.

OS prerequisites are listed by `library.os.prereqs.prereq_packages`. `kernel-devel` and `kernel-headers` are pinned to the running kernel. The list includes `nftables` (install precheck) and `bzip2` (CES S3 deploy precheck on protocol nodes). `prepare_nodes` installs that list with `dnf` on every Scale node in parallel (same for RHSM register and admin peer SSH setup). VSI create was already parallel.

RHEL BYOL custom images often have no files under `/etc/yum.repos.d`. When `os.*.subscription.enabled` is true, `workflows/scale/subscription.py` runs `subscription-manager register` (activation key preferred, or username/password) and `subscription-manager repos --enable …` on each Scale node **before** `dnf`. Register, attach, and repo enable each retry a few times; then the workflow checks `subscription-manager identity` and `repos --list-enabled`. Put secrets in `credentials.yaml` under `rhel_subscription`. Optional `serverurl` / `baseurl` are passed to `subscription-manager register`. If `subscription.repos` is omitted, repo ids are loaded from `configs/os/rhel-<major>.yaml` (override with `release:` on the OS profile).

`prepare_nodes` calls `workflows.scale.peer_ssh.ensure_mesh_ssh_for_cluster` for **full-mesh** root SSH (required by `spectrumscale install --precheck`): shared keypair on every Scale node, `/etc/hosts`, `known_hosts`, and BatchMode verify for every hostname pair. Verify runs with a capped worker pool (8) and retries each edge up to **5** times (**5s** apart) so transient `kex_exchange_identification: Connection reset by peer` / sshd `MaxStartups` drops during parallel checks do not fail Jenkins deploy or GPFS client join. There is no separate CLI — mesh SSH is part of `ceph-zypper deploy`. The shared root key is created once on the admin/donor VSI (`test -f /root/.ssh/id_rsa || ssh-keygen`) and reused on continue-deploy; it is not stored on the controller. Fetching that private key uses `secret=True` so PEM material never appears in Jenkins logs. Re-running deploy without `--fresh` re-applies mesh. After adding a node in code/tests, call `ensure_mesh_ssh(nodes, runner, key_donor=admin)` with the full membership list.

SSH logging uses the standard logger (`helpers.ssh`). Default `--ssh-log summary` announces **before** the wait, logs `Still running: … (Ns elapsed)` every 30s while a quiet CLI runs, then prints a compact response/exit (empty streams omitted; labels only when both streams have content, or stderr-only):

```
Running command: /usr/lpp/mmfs/bin/mms3 account create zyp-acc-1 … on 10.243.36.93 (root)
  Account zyp-acc-1 created successfully
  exit: 0 (5.2s)
```

There is no SSH START/END chrome. `--ssh-log full` streams each stdout/stderr line live after the same announce (plus the same 30s progress lines if the remote is quiet). Failures use the same shape at ERROR. Path probes and housekeeping stay at DEBUG. Private-key PEM and `mms3 account` key tokens are redacted in logs only. Pytest wraps each case with `TEST START` / `TEST END` (raw newline before the formatted line so `-v` + `-s` do not mash the nodeid). Console logging uses the current `sys.stderr` so without `-s` capture hides INFO (`--log-file` still records DEBUG). Pass `ceph-zypper run-tests … -s` for live console INFO (not `… -- -s`). Avoid `--log-cli-level` (duplicates every line).
