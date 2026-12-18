# OCP Virtualization Scale deploy

Scale clusters on **OpenShift Virtualization** (KubeVirt) use `infra: ocpvirt`.
This page covers profiles, tenants, and CES VIP addressing. Shared CES protocol
behavior remains in [ces-protocols.md](ces-protocols.md).

## Context

Shipped example: [`deployments/infra/scale/scale-ocpvirt-ces.yaml`](../deployments/infra/scale/scale-ocpvirt-ces.yaml)

- Same four-node CES layout as IBM VPC CES (protocol client + optional `access: gpfs`)
- `os_profile: rhel9-ocpvirt` (lab DataSource `rhel96`; RHSM on; `secure_boot: false`)
- Nodes are KubeVirt VMs (`o1.large`)

```bash
ceph-zypper deploy \
  --context deployments/infra/scale/scale-ocpvirt-ces.yaml \
  --env-name my-ocp-scale \
  --installer-export /path/to/Storage_Scale_*-Linux-install
```

Run from a host that reaches the OpenShift API and guest IPs.

## Tenants / profiles

Defaults live under `ocpvirt.*` in [`configs/configuration.yaml`](../configs/configuration.yaml)
and infra knobs in [`configs/infra.yaml`](../configs/infra.yaml). Select a tenant via:

- `ocpvirt.namespace` in credentials
- `--ocpvirt-namespace`
- context `infra_profile`

Shipped tenants include `rdu3_ceph_core` (default), `rdu3_ceph_ci`, `rdu3_ceph_jenkins`.

## CES / VIP addresses

On OCP Virt, CES addresses come from Multus NAD `ceph-public`:

- Prefer `ces_ip_pool` on the tenant (e.g. three VIPs for three protocol nodes on `rdu3_ceph_core`)
- Other tenants may use `ces_ip_start`

Secondary VPC-style bind / IP spoofing are **no-ops** on OCP Virt; Scale hosts CES
aliases in-guest. The toolkit still pins each VIP to a protocol node
(`mmces address move` + node-affinity) — see [ces-protocols.md](ces-protocols.md).

## ZGW on OCP Virt

ZGW is still opt-in via `services.zgw` + role `zgw` on a protocol node (same as IBM Cloud).
The lab daemon listens on the protocol node **private IP** `:8000`, not the CES VIP,
until product CES integration. See [zipper-nsfs.md](zipper-nsfs.md).
