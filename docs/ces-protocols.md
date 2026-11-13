# CES protocols

The context lists protocols under `services.ces.protocols`. Supported names are `nfs`, `smb`, and `s3`. `enable` rejects any other name.

The HA example enables NFS and SMB and sets `address_count` to the number of protocol nodes. The toolkit receives those addresses as one `config protocols -e` list.

Client tests mount from a client VSI using the CES address and the filesystem mount (`/ibm/scale_volume` by default). The sanity test is marked `nfs` and skips until a cluster is deployed.

`mmnfs`, `mmces`, and `mmuserauth` exist for later administration. Their methods accept only `export list|add|remove`, `service list|enable|disable`, and `service list|create` with file/userdefined authentication. They are not called by the install sequence.
