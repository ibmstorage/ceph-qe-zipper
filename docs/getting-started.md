# Getting started

Two install paths. Pick one.

## Operator — run deploy, tests, and teardown

Use this when you only need the `ceph-zypper` CLI against the lab. You do **not** need `make install-dev`, unit tests, or `make check`.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
make install
```

That installs the package in editable mode with runtime dependencies only (PyYAML, pytest, paramiko, boto3/botocore, IBM VPC SDKs, kubernetes for OCP Virt) and puts `ceph-zypper` on `PATH`. Re-run `make install` after pulling CES S3 or ocpvirt changes.

Then:

1. Copy [`configs/credentials.yaml.example`](../configs/credentials.yaml.example) to `configs/credentials.yaml` (gitignored).
2. Fill secrets for the infra you use:

   | Infra | Required in `credentials.yaml` |
   |-------|--------------------------------|
   | IBM Cloud | `accounts.ibm_qe.ibmcloud.api_key`; `ssh_private_key` matching a VPC key in `ssh_key_names` (lab default: `ci-user-rsa-fips`) |
   | OCP Virt | `ocpvirt.token`; CA (`ssl_ca_cert` or `certificate_authority_data`); `ssh_private_key` + `ssh_authorized_keys`; `rhel_subscription`. No IBM `api_key`. |

   OCP deploy must run from a host that reaches the OpenShift API and Multus guest IPs (typically the jump VM). Context: `deployments/infra/scale/scale-ocpvirt-ces.yaml`.
3. Set `ssh_authorized_keys` to local `.pub` files (injected after create; also baked into ocpvirt cloud-init). Missing paths fail **before** any cloud create.
4. Set `rhel_subscription` (`username` + `password`, or `org_id` + `activation_key`) for IBM BYOL (`rhel9-default`) and OCP Virt (`rhel9-ocpvirt` / `rhel10-ocpvirt`) — both lab images need RHSM before `dnf`.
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

# OCP Virtualization (from the jump host)
ceph-zypper deploy \
  --context deployments/infra/scale/scale-ocpvirt-ces.yaml \
  --env-name my-ocp-scale \
  --installer-export /path/to/Storage_Scale_Advanced-6.0.1.2-x86_64-Linux-install \
  --ssh-public-key ~/.ssh/id_ed25519.pub

ceph-zypper teardown \
  --context deployments/infra/scale/scale-ocpvirt-ces.yaml \
  --env-name my-ocp-scale \
  --level all
```

ZGW (RGW NSFS): opt-in via context `services.zgw` + node role `zgw` on a **protocol** node (example `scale-ibm-vpc-ces-s3-zgw.yaml`). Deploy order: Scale → CES (if any) → ZGW. Without `services.zgw`, deploy is Scale/CES only. Brownfield: call `workflows.zgw.bringup` from tests. See [zipper-nsfs.md](zipper-nsfs.md). NooBaa CES S3 is independent — you can run Scale without S3, or ZGW without NooBaa; they are not a drop-in for each other yet.

Dry-run (no cloud or SSH):


```bash
ceph-zypper deploy \
  --context deployments/infra/scale/scale-ibm-vpc-ces.yaml \
  --env-name my-run \
  --dry-run \
  --installer-export nfs.lab.example:/export/scale
```

Continue vs fresh:

- **Default:** reuse VSIs and reserved IPs whose names already match this `--env-name`, wait for SSH, then continue install. Use this after an interrupted deploy.
- **`--fresh`:** tear down `{env-name}-*` resources first, then create a new cluster.

```bash
# Continue / resume same env name
ceph-zypper deploy --context ... --env-name test-scale-001 ...

# Wipe that env and create from scratch
ceph-zypper deploy --context ... --env-name test-scale-001 --fresh ...
```

Progress and logs:

- Deploy prints a plan and preflight summary before creating VSIs.
- VSI create runs in parallel; each node logs status changes, SSH wait, and ready.
- `-v` / `--verbose` enables DEBUG on the console.
- `--log-file /path/to/deploy.log` always writes DEBUG (full SSH transcripts) even when the console stays INFO.
- `--ssh-log summary` (default): INFO `Running command: …` **before** the wait, `Still running: … (Ns elapsed)` every 30s for long quiet CLIs, then compact response/exit (empty streams omitted). `--ssh-log full`: same announce + progress, and stream each stdout/stderr line live as it arrives. Override with `ZYPPER_SSH_LOG=summary|full`.
- `ceph-zypper run-tests` does **not** force `-s`. Without `-s`, pytest capture hides console INFO (``--log-file`` still gets DEBUG). For live `TEST START` / `step()` / SSH / S3 lines: `… -s` (not `… -- -s`). Do not use `--log-cli-level` (duplicates every line). Console logging follows the current `sys.stderr` so capture actually works; `TEST START`/`END` emit a raw newline before the formatted line so `-v` nodeids do not mash onto the banner when `-s` is on.

```bash
ceph-zypper deploy \
  --context deployments/infra/scale/scale-ibm-vpc-ces.yaml \
  --env-name my-run \
  --installer-source local \
  --installer-export /path/to/scale-installers \
  --installer-filename Storage_Scale_Advanced-6.0.1.2-x86_64-Linux-install \
  --log-file work/context/my-run/deploy.log
```

Lab VPC / OS / Scale / OCP Virt tenants live in [`configs/configuration.yaml`](../configs/configuration.yaml); shared OCP Virt defaults in [`configs/infra.yaml`](../configs/infra.yaml). Local secrets and key paths live only in `credentials.yaml`.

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
