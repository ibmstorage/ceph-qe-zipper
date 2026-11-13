# Development

```bash
python3.12 -m venv .venv
source .venv/bin/activate
make install-dev
make test-unit
make check
```

`make install-dev` installs git hooks. A commit runs the same suite CI runs: formatting, ruff, mypy, bandit, unit tests, and a load of every shipped deployment YAML.

Do not bypass a failing hook. Bandit must pass; it is not optional.

Unit tests must not call IBM Cloud or SSH. Scale command tests use `RecordingRunner` and compare argv lists.
