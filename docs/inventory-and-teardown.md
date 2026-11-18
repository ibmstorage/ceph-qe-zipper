# Inventory and teardown

IBM resources created for an environment carry these tags (and names prefixed with `--env-name`):

| Tag | Value |
|-----|--------|
| `zypper-env` | `--env-name` |
| `zypper-cluster` | cluster id from the context |
| `zypper-role` | `scale` or `client` |

Teardown lists resources by name prefix `{env-name}-` (VSI, reserved IP, volume). `work/context/{env}/run.yaml` records the context path, protocols, CES addresses, and instance ids. A missing manifest does not block prefix-based cleanup.

## Continue vs fresh deploy

By default, `ceph-zypper deploy --env-name <name>` **reuses** reserved IPs and VSIs that already use the expected names (`{env}-{cluster}-{node}`), waits for them to be running and SSH-ready, then continues bootstrap and the toolkit. That is the path after an interrupted run.

`ceph-zypper deploy --env-name <name> --fresh` tears down `{env-name}-*` first (same idea as `teardown --level all`), then creates a new set of resources. Use `--fresh` when you want a clean cluster under the same env name.

| `--level` | Effect |
|-----------|--------|
| `ces` | Logged only in v1 (needs a live Scale cluster) |
| `scale` | Logged only in v1 |
| `all` | Delete VSIs, **wait until they are gone**, then retry leftover volumes and reserved IPs whose names start with the env prefix |

Teardown no longer uses a short sleep after `delete_instance`. It polls until each VSI is absent, then retries volume and reserved-IP deletes (they stay 409-attached / in-use until the instance finishes deleting). If leftovers remain after retries, teardown exits non-zero — re-run it.

```bash
ceph-zypper teardown --env-name my-run --level all
ceph-zypper teardown --env-name my-run --level all --dry-run
```

Writes of `run.yaml` fail the deploy step if they fail. A warning without a failure is not acceptable after a resource has been created.
