# Module layout and import rules

## Layers

| Layer | Path | Role | May import |
|-------|------|------|------------|
| CLI | `cli/` | `ceph-zypper` | `framework/`, pytest |
| Framework | `framework/` | Context, fixtures | `workflows/`, `library/`, `constants/` |
| Workflows | `workflows/` | Toolkit steps over `ClusterSpec` | `library/`, `helpers/` |
| Library | `library/` | Scale verbs, OS package lists, cloud tags | SDKs and helpers only |
| Tests | `tests/` | Pytest | `framework/` fixtures and public helpers |

## Do not

- Import `framework/` from `library/`
- Import `tests/` from `framework/`
- Put IBM Cloud API calls in `framework/context/`
- Build Scale commands as shell strings
- Treat a `state.json` file as the teardown inventory

## Where to add code

| Task | Location |
|------|----------|
| New documented `spectrumscale` or `mm*` verb | `library/scale/` plus a unit test for the argv |
| New install step | `workflows/scale/` taking a `ClusterSpec` |
| New profile | `configs/configuration.yaml` / `configs/infra.yaml` (OCP Virt) and `configs/README.md` |
| New environment | `deployments/infra/scale/*.yaml` and `deployments/README.md` |
| ZGW / RGW NSFS bring-up | `library/zgw/` + `workflows/zgw/bringup.py` (protocol nodes with role `zgw`; opt-in `services.zgw`) |
| Zipper S3 live suites | `tests/s3/zipper_*` + `tests/s3/_zipper_s3_aliases.py` (`-m zipper`) |
| OCP Virt / KubeVirt cloud | `library/ocpvirt/` + shared defaults in `configs/infra.yaml`, tenants in `configuration.yaml` |
| Live test | `tests/sanity/` or `tests/protocols/` |
| Fixture | `framework/fixtures/` |

## Work directory

Cloud resources are found by name prefix `{env-name}-` and tags `zypper-env`, `zypper-cluster`, and `zypper-role`. The run manifest is a hint for tests, not the teardown inventory.

```text
work/context/{env-name}/
├── run.yaml
├── logs/
└── artifacts/
```

`ceph-zypper deploy` writes `run.yaml` after provision and toolkit. `ceph-zypper teardown --level all` deletes cloud resources by env name prefix (IBM VPC or OCP Virt VMs, selected via `--context` or `--infra`).

## Docs with every change

When you change a public surface, update the matching README or `docs/` page in the same change. Operator vs developer install lives in [docs/getting-started.md](docs/getting-started.md). Full mapping: [CONTRIBUTING.md](CONTRIBUTING.md#documentation-priority).
