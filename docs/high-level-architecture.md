# Architecture

`ceph-zypper` loads a deployment YAML, merges profiles from `configs/configuration.yaml`, and builds a `ClusterSpec`. Workflows call `library/scale` methods. Those methods emit one argv list per documented verb.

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
- Each NSD has a primary and, when replicas are 2, a secondary in another failure group
- Quorum and manager roles are explicit in the HA example

The same functions install a one-node layout. There is no second deployer.

`ceph-zypper deploy` in this phase only validates that spec. Filling private IPs, hostnames, device paths, and CES addresses is required before `execute_toolkit` and is not done yet.

Live tests use fixtures that skip unless `run-tests` passed `--zypper-env-name`.
