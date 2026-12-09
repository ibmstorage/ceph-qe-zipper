# Architecture

`ceph-zypper` loads a deployment YAML, merges profiles from `configs/configuration.yaml` plus sibling `configs/infra.yaml` (OCP Virt), and builds a `ClusterSpec`. Workflows call `library/scale` methods. Those methods emit one argv list per documented verb.

```text
cli deploy / teardown / run-tests
        |
        v
framework.context  ->  ClusterSpec
        |
        v
workflows.scale.execute_toolkit
        |
        v
library.scale.SpectrumScale  ->  helpers.ssh.CommandRunner
```

High availability is fields on the spec:

- Several protocol nodes and the same number of CES addresses
- Each NSD has a primary; a secondary (`-s`) is added only when `filesystem.nsd_access: shared` (dual-attach disks). IBM Cloud VPC uses `local` (shared-nothing): primary only, with filesystem replicas across failure groups (applied after deploy via `mmchfs` / `mmrestripefs`)
- Quorum and manager roles are explicit in the HA example

The same functions install a one-node layout. There is no second deployer.

`ceph-zypper deploy` in this phase only validates that spec. Filling private IPs, hostnames, device paths, and CES addresses is required before `execute_toolkit` and is not done yet.

Live tests use fixtures that skip unless `run-tests` passed `--zypper-env-name`.
