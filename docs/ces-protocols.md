# CES protocols

The context lists protocols under `services.ces.protocols`. Supported names are `nfs`, `smb`, and `s3`. `enable` rejects any other name.

The HA example enables NFS and SMB and sets `address_count` to the number of protocol nodes. The toolkit receives those addresses as one `config protocols -e` list.

Reserved CES IPs must resolve on Scale nodes before `mmces address add` (part of `spectrumscale deploy`). Deploy installs `/etc/hosts` lines `ces-ip-N` for each pool address on Scale nodes and on protocol client VSIs. Clients use those IPs (or names) for NFS/SMB I/O.

On IBM Cloud VPC, creating the reserved IP and adding a guest alias is not enough: deploy also **binds each CES reserved IP as a secondary address** on the matching protocol node VNI and enables **IP spoofing**. VSIs are created with `primary_network_attachment` + VNI (classic `primary_network_interface` cannot bind secondaries). Each VNI gets a **VPC-unique** name derived from the instance name (a shared name like `eth0` makes parallel creates fail). Without that bind, clients see `Destination Host Unreachable` / ARP failure even when `mmces` and `ip addr` look correct on the protocol node. Full CES failover automation (`mmcesExtendedIpMgmt`) is a follow-up; static bind unblocks IO. Classic-NIC VSIs from older deploys must be recreated (`--fresh` / teardown + deploy).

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
- For GPFS: POSIX write/read on the Scale client mount (`filesystem_mount`)

`mmnfs`, `mmces`, and `mmuserauth` library wrappers exist for administration. Deploy enables protocols via `spectrumscale enable` but does not yet create SMB shares. If `spectrumscale deploy` fails while running `mmces service enable` because of `mmfsEnvLock`, the toolkit recovers by waiting for the lock and retrying `mmces service enable` for missing protocols (3 attempts, 30s apart; see `docs/scale-install.md`). On first NFS sanity run, if missing: `mmuserauth service create --data-access-method file --type userdefined`, then `mmnfs export add`.
