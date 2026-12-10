# CES protocols

The context lists protocols under `services.ces.protocols`. Supported names are `nfs`, `smb`, and `s3`. `enable` rejects any other name.

### CES S3 (NooBaa)

CES S3 is Scale’s integrated S3 stack (NooBaa NSFS on protocol nodes). Buckets map to directories on the Scale filesystem.

Lab alternative (standalone RGW NSFS / **ZGW** on protocol-node `:8000`, not wired into `mms3`/`mmces`): [zgw-rgw-nsfs-install.md](zgw-rgw-nsfs-install.md).

**Deploy procedure (lab):**

1. Use a context with dedicated protocol nodes and **`protocols: [s3]`** only (example: `deployments/infra/scale/scale-ibm-vpc-ces-s3.yaml` — no NFS/SMB).
2. `ceph-zypper deploy` → toolkit `spectrumscale enable s3` then `spectrumscale deploy` (alternate on a live CES cluster: `mmces service enable S3`).
3. After CES address pin, `workflows/scale/ces_s3_setup.py` sets `mms3 config change ALLOW_HTTP=true --force` (Scale defaults to HTTPS-only; `--force` skips the interactive restart prompt so non-interactive SSH cannot hang), creates `{mount}/s3` + bucket dirs **owned by the account uid/gid** (NSFS authorizes PutObject via POSIX), then `mms3 account create` + `mms3 bucket create` (idempotent). Non-secret metadata is written to `run.yaml` under `s3:` (`scheme`/`port`/`ssl_port`/`allow_http`); access keys are fetched at test time via `mms3 account list`.
4. Clients use path-style boto3 against CES IPs. Default suite traffic uses HTTP `:6001` when `ALLOW_HTTP=true`. Transport tests also cover HTTPS `:6443` (self-signed; verify disabled). Root-owned bucket dirs cause `PutObject` → `AccessDenied` while `ListBuckets`/`HeadBucket` still succeed. Deploy-time setup chowns the paths; live suites also re-apply `chown`/`chmod` via the `ensure_s3_bucket_writable` session fixture so older envs recover without redeploy.

Live suites live under `tests/s3/` (sanity, integrity, multipart, auth/policy/accounts, security, concurrency, versioning, lifecycle, performance, multiprotocol, e2e). Markers include `s3`, `multipart`, `auth`, `concurrency`, `versioning`, `lifecycle`, `performance`, `multiprotocol`, `e2e`, `load`. **Manual TC manuals** (client **and** Scale dual-plane commands + validation): [s3-test-cases/](s3-test-cases/README.md) — especially [00b-scale-cluster-validation.md](s3-test-cases/00b-scale-cluster-validation.md). Plan-ID tracker: [s3-test-coverage.md](s3-test-coverage.md). External ces_s3 inventory: [s3-ces-s3-inventory.md](s3-ces-s3-inventory.md).

The HA example enables NFS and SMB and sets `address_count` to the number of protocol nodes. The toolkit receives those addresses as one `config protocols -e` list.

Reserved CES IPs must resolve on Scale nodes before `mmces address add` (part of `spectrumscale deploy`). Deploy installs `/etc/hosts` lines `ces-ip-N` for each pool address on Scale nodes and on protocol client VSIs. Clients use those IPs (or names) for NFS/SMB I/O.

On IBM Cloud VPC, creating the reserved IP and adding a guest alias is not enough: deploy also **binds each CES reserved IP as a secondary address** on the matching protocol node VNI and enables **IP spoofing**. VSIs are created with `primary_network_attachment` + VNI (classic `primary_network_interface` cannot bind secondaries). Each VNI gets a **VPC-unique** name derived from the instance name (a shared name like `eth0` makes parallel creates fail). Without that bind, clients see `Destination Host Unreachable` / ARP failure even when `mmces` and `ip addr` look correct on the protocol node. Full CES failover automation (`mmcesExtendedIpMgmt`) is a follow-up; static bind unblocks IO. Classic-NIC VSIs from older deploys must be recreated (`--fresh` / teardown + deploy).

On OCP Virt, CES/VIP addresses come from Multus NAD `ceph-public` (`ces_ip_pool` / `ces_ip_start` in `configuration.yaml`). Secondary bind / IP spoofing are no-ops; Scale hosts the CES aliases in-guest and the toolkit still pins each VIP to a protocol node. Tenants and defaults: [ocpvirt-scale.md](ocpvirt-scale.md).

After `spectrumscale deploy`, the toolkit **pins** each CES pool IP onto `protocol_nodes[i]` (same order as the VPC secondary bind) via `mmces address move`, then sets `mmces address policy node-affinity` so Scale does not freely rebalance away from that map. Without the pin, toolkit rebalance can place a CES IP on a node that does not hold the matching VPC secondary — clients then see NFS mount timeouts on that address.

**Client roles (never both on one host):**

| `clients.*.access` | Role | Tests |
|--------------------|------|-------|
| `protocol` (default) | Plain Linux; CES NFS/SMB | `nfs` / `smb` markers |
| `gpfs` | Scale client join + POSIX mount | `gpfs` marker |

`ceph-zypper run-tests` loads `work/context/<env>/run.yaml` and:

- Skips `nfs`/`smb`/`s3` markers when that protocol is not in the manifest
- Skips `gpfs` when `scale_clients` is empty
- For NFS: ensures CES file auth (`mmuserauth` userdefined) and an `mmnfs` export, mounts a CES IP on the **protocol** client (tries each pool address until mount succeeds), runs a small write/read
- For SMB: placeholder skip until AD/LDAP auth + `mmsmb` export are part of deploy (userdefined is NFS-oriented)
- For S3: uses deploy-time account/bucket; boto3 against CES endpoints (try each CES IP); optional S3↔POSIX checks on the GPFS client
- For GPFS: POSIX write/read on the Scale client mount (`filesystem_mount`)

`mmnfs`, `mmces`, `mms3`, and `mmuserauth` library wrappers exist for administration. Deploy enables protocols via `spectrumscale enable` but does not yet create SMB shares. If `spectrumscale deploy` fails while running `mmces service enable` because of `mmfsEnvLock`, the toolkit recovers by waiting for the lock and retrying `mmces service enable` for missing protocols (3 attempts, 30s apart; see `docs/scale-install.md`). On first NFS sanity run, if missing: `mmuserauth service create --data-access-method file --type userdefined`, then `mmnfs export add`.
