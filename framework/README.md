# Framework

The framework loads contexts, drives deploy/teardown, and exposes pytest fixtures.

| Path | Role |
|------|------|
| `context/loader.py` | YAML merge, IBM api_key resolution, shipped-config check |
| `context/models.py` | `ClusterSpec`, `NodeSpec`, `CesSpec`, `FilesystemSpec` |
| `context/validate.py` | Roles, protocols, replica placement |
| `context/nsd.py` | NSD layout from `nsd_access` (`local` primary-only vs `shared` + secondary) |
| `context/run_manifest.py` | Write/load `work/context/<env>/run.yaml` |
| `platforms/scale/deployer.py` | Provision → bootstrap → toolkit → manifest |
| `fixtures/` | Live `run_manifest`, CES/protocol/gpfs client IPs, `ssh_runner`, NFS mount with CES IP fallback, CES S3 client fixtures (FS chown + PutObject probe / bucket recreate on sticky Deny) / GPFS IO helpers |

Live fixtures skip unless `tests/zypper_plugin.py` received `--zypper-env-name`.
