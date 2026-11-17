# Getting started

Two install paths. Pick one.

## Operator — run deploy, tests, and teardown

Use this when you only need the `ceph-zypper` CLI against the lab. You do **not** need `make install-dev`, unit tests, or `make check`.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
make install
```

That installs the package in editable mode with runtime dependencies only (PyYAML, pytest, paramiko, IBM VPC SDKs) and puts `ceph-zypper` on `PATH`.

Then:

1. Copy [`configs/credentials.yaml.example`](../configs/credentials.yaml.example) to `configs/credentials.yaml` (gitignored).
2. Set `accounts.ibm_qe.ibmcloud.api_key`.
3. Set `ssh_private_key` to a private key that matches **at least one** IBM Cloud key in `configuration.yaml` `ssh_key_names` (lab default includes `ceph-qe-sa`). Those IBM Cloud keys are attached at VSI create.
4. Set `ssh_authorized_keys` to local `.pub` files to append after create (laptop keys not in IBM Cloud). Missing paths fail **before** any cloud create.
5. Point deploy at a local Scale installer file or folder (`--installer-export`), or set `scale_installer` in credentials.

```bash
ceph-zypper deploy \
  --context deployments/infra/scale/scale-ibm-vpc-ces.yaml \
  --env-name my-run \
  --installer-export /path/to/Storage_Scale_Advanced-6.0.1.2-x86_64-Linux-install

ceph-zypper run-tests \
  --context deployments/infra/scale/scale-ibm-vpc-ces.yaml \
  --env-name my-run \
  -m sanity

ceph-zypper teardown --env-name my-run --level all
```

Dry-run (no IBM Cloud or SSH):

```bash
ceph-zypper deploy \
  --context deployments/infra/scale/scale-ibm-vpc-ces.yaml \
  --env-name my-run \
  --dry-run \
  --installer-export nfs.lab.example:/export/scale
```

Lab VPC names and the RHEL image live in [`configs/configuration.yaml`](../configs/configuration.yaml). Local secrets and key paths live only in `credentials.yaml`.

## Developer — change the code and pass the gate

Use this when you edit the repository, open a PR, or run the same checks as CI.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
make install-dev
make test-unit
make check
```

`make install-dev` installs runtime deps plus black, isort, ruff, mypy, bandit, pytest-cov, and pre-commit hooks. A commit runs that suite. Do not skip a failing hook. Bandit is required.

Details: [CONTRIBUTING.md](../CONTRIBUTING.md).

## Documentation is required with every change

Docs are not optional follow-up work. When behavior, CLI flags, profiles, workflows, or install steps change, update the matching docs **in the same change**. See [CONTRIBUTING.md](../CONTRIBUTING.md#documentation-priority) and the Cursor rule `.cursor/rules/docs-readme-sync.mdc`.
