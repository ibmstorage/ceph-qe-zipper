# Inventory and teardown

IBM resources created for an environment carry these tags (and names prefixed with `--env-name`):

| Tag | Value |
|-----|--------|
| `zypper-env` | `--env-name` |
| `zypper-cluster` | cluster id from the context |
| `zypper-role` | `scale` or `client` |

Teardown lists resources by name prefix `{env-name}-` (VSI, reserved IP, volume). `work/context/{env}/run.yaml` records the context path, protocols, CES addresses, and instance ids. A missing manifest does not block prefix-based cleanup.

| `--level` | Effect |
|-----------|--------|
| `ces` | Logged only in v1 (needs a live Scale cluster) |
| `scale` | Logged only in v1 |
| `all` | Delete VSIs, then leftover volumes, then reserved IPs whose names start with the env prefix |

```bash
ceph-zypper teardown --env-name my-run --level all
ceph-zypper teardown --env-name my-run --level all --dry-run
```

Writes of `run.yaml` fail the deploy step if they fail. A warning without a failure is not acceptable after a resource has been created.
