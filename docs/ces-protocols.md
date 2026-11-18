# CES protocols

The context lists protocols under `services.ces.protocols`. Supported names are `nfs`, `smb`, and `s3`. `enable` rejects any other name.

The HA example enables NFS and SMB and sets `address_count` to the number of protocol nodes. The toolkit receives those addresses as one `config protocols -e` list.

Reserved CES IPs must resolve on Scale nodes before `mmces address add` (part of `spectrumscale deploy`). Deploy installs `/etc/hosts` lines `ces-ip-N` for each pool address on Scale nodes and on client VSIs. Clients use those IPs (or names) for NFS/SMB I/O; they must also be reachable on the VPC network.

Client tests mount from a client VSI using the CES address and the filesystem mount (`/ibm/scale_volume` by default).

`ceph-zypper run-tests` loads `work/context/<env>/run.yaml` and:

- Skips `nfs`/`smb`/`s3` markers when that protocol is not in the manifest
- For NFS: ensures CES file auth (`mmuserauth` userdefined) and an `mmnfs` export, mounts the first CES IP on the client, runs a small write/read
- For SMB: placeholder skip until AD/LDAP auth + `mmsmb` export are part of deploy (userdefined is NFS-oriented)

`mmnfs`, `mmces`, and `mmuserauth` library wrappers exist for administration. Deploy enables protocols via `spectrumscale enable` but does not yet create SMB shares. On first NFS sanity run, if missing: `mmuserauth service create --data-access-method file --type userdefined`, then `mmnfs export add`.
