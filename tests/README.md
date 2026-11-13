# Tests

| Path | Run by | Needs cloud |
|------|--------|-------------|
| `tests/unit/` | `make test-unit`, pre-commit, CI | no |
| `tests/integration/` | `make test-integration` | no |
| `tests/sanity/` | `ceph-zypper run-tests` | yes, after a live deploy |

Unit tests load the YAML under `deployments/` and `configs/`. They do not read `configs/credentials.yaml`. Deploy unit tests use `FakeCloudProvider` and `RecordingRunner` (`--dry-run`).

`tests/unit/test_scale_verbs.py` locks argv for supported verbs. `tests/unit/test_toolkit.py` locks the HA install sequence. `tests/unit/test_deploy.py` covers provision, dry-run deploy, and teardown.
