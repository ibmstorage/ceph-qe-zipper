# Contributing

## Install for development

```bash
python3.12 -m venv .venv
source .venv/bin/activate
make install-dev
make test-unit
make check
```

`make install-dev` installs the package with `[dev]` extras and git pre-commit hooks. A commit runs the same suite CI runs: formatting, ruff, mypy, bandit, unit tests, and a load of every shipped deployment YAML.

Operators who only run deploy/teardown should use `make install` instead. See [docs/getting-started.md](docs/getting-started.md).

Do not bypass a failing hook. Bandit must pass; it is not optional.

Unit tests must not call IBM Cloud or SSH. Scale command tests use `RecordingRunner` and compare argv lists.

## Documentation priority

Documentation updates are **required in the same change** as the code they describe. Do not land behavior without docs and “fix the README later.”

Treat docs as part of the definition of done:

1. Update the matching package README and any `docs/*.md` page that would otherwise be wrong.
2. Update root [`README.md`](README.md) when CLI flags, quickstart, or install paths change.
3. Update [`MODULES.md`](MODULES.md) when layers, import rules, or `work/` layout change.
4. Update [`configs/README.md`](configs/README.md) / [`deployments/README.md`](deployments/README.md) when profiles or context fields change.
5. Keep examples copy-pasteable (real flag names, real profile names).

| Surface changed | Docs to update in the same PR |
|-----------------|--------------------------------|
| CLI / quickstart / install | `README.md`, `docs/getting-started.md` |
| Credentials or SSH keys | `configs/README.md`, `configs/credentials.yaml.example`, `docs/getting-started.md` |
| Profiles / configuration | `configs/README.md`, `configs/configuration.yaml` / `configs/infra.yaml` comments |
| Deployments / topology | `deployments/README.md`, example YAML |
| Scale install / toolkit | `docs/scale-install.md`, `docs/storage-scale.md` if product story changes |
| Inventory / teardown | `docs/inventory-and-teardown.md`, `MODULES.md` |
| Layers / new packages | `MODULES.md`, package `README.md` |
| CES / protocols | `docs/ces-protocols.md` |
| CES S3 live tests | `docs/s3-test-cases/` suite manuals (commands + validation), matching pytest docstrings, `docs/s3-test-coverage.md`, `docs/s3-ces-s3-inventory.md` when mapping ces_s3, `tests/README.md` |

The Cursor rule [`.cursor/rules/docs-readme-sync.mdc`](.cursor/rules/docs-readme-sync.mdc) enforces the same mapping for agent edits. Reviewers should reject PRs that change public behavior without the matching doc updates.
