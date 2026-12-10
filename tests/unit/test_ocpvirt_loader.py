"""Loader + dry-run smoke for ocpvirt contexts."""

from __future__ import annotations

from pathlib import Path

from framework.context.loader import ROOT, load_env_context, validate_shipped_configs
from framework.platforms.scale.deployer import deploy_environment
from tests.unit.support import write_test_credentials

_SHIPPED_OCPVIRT = (
    "rdu3_ceph_core",
    "rdu3_ceph_ci",
    "rdu3_ceph_jenkins",
)


def test_load_ocpvirt_shipped_context() -> None:
    env = load_env_context(
        ROOT / "deployments/infra/scale/scale-ocpvirt-ces.yaml",
        env_name="shipped-ocp",
        configuration=ROOT / "configs/configuration.yaml",
        credentials=None,
    )
    cluster = env.clusters["scale-1"]
    assert cluster.infra == "ocpvirt"
    assert cluster.infra_profile == "rdu3_ceph_core"
    assert cluster.os_profile == "rhel9-ocpvirt"
    rhsm = cluster.resolved.get("rhsm")
    assert rhsm is not None
    assert getattr(rhsm, "enabled", False) is True
    ocp = cluster.resolved["ocpvirt"]
    assert ocp["namespace"] == "ceph-core--runtime-int"
    assert ocp.get("ces_ip_pool") == [
        "192.168.12.11",
        "192.168.12.12",
        "192.168.12.13",
    ]
    assert env.clients["client-1"].infra == "ocpvirt"

    assert env.clients["client-1"].os_profile == "rhel9-ocpvirt"


def test_all_shipped_ocpvirt_profiles_load() -> None:
    from framework.context.loader import load_ocpvirt_runtime

    starts: set[str] = set()
    for name in _SHIPPED_OCPVIRT:
        ocp, _auth = load_ocpvirt_runtime(
            configuration=ROOT / "configs/configuration.yaml",
            credentials=None,
            infra_profile=name,
        )
        assert ocp["server"]
        assert ocp["namespace"]
        assert ocp["storage_class"]
        assert ocp["network"]
        assert ocp.get("ces_ip_start") or ocp.get("ces_ip_pool")
        assert "extends" not in ocp
        assert "rhel96" in (ocp.get("datasources") or {})
        assert "{namespace}" not in str(ocp.get("datasources"))
        assert ocp["datasources"]["rhel96"] == (f"datasource://{ocp['namespace']}/rhel96-iso")
        start = str(ocp.get("ces_ip_start") or "")
        if start:
            assert start not in starts, f"duplicate ces_ip_start {start} on {name}"
            starts.add(start)
        pool = ocp.get("ces_ip_pool")
        if isinstance(pool, list) and pool:
            for addr in pool:
                assert str(addr) not in starts, f"duplicate CES/VIP {addr} on {name}"
                starts.add(str(addr))

        env = load_env_context(
            ROOT / "deployments/infra/scale/scale-ocpvirt-ces.yaml",
            env_name=f"shipped-{name}",
            configuration=ROOT / "configs/configuration.yaml",
            credentials=None,
            ocpvirt_namespace=name,
        )
        assert env.clusters["scale-1"].infra_profile == name


def test_ocpvirt_extends_base_is_not_selectable() -> None:
    import pytest

    from framework.context.errors import ContextError
    from framework.context.loader import load_ocpvirt_runtime

    with pytest.raises(ContextError, match="missing keys: namespace"):
        load_ocpvirt_runtime(
            configuration=ROOT / "configs/configuration.yaml",
            credentials=None,
            infra_profile="rdu3_defaults",
        )


def test_ocpvirt_namespace_from_credentials(tmp_path: Path) -> None:
    """credentials ocpvirt.namespace selects configuration profile when CLI unset."""
    import copy

    import yaml

    from framework.context.loader import load_profiles

    cfg = copy.deepcopy(load_profiles(ROOT / "configs/configuration.yaml"))
    base = cfg["ocpvirt"]["rdu3_ceph_core"]
    cfg["ocpvirt"]["lab-other"] = dict(base)
    cfg_path = tmp_path / "configuration.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    creds = tmp_path / "credentials.yaml"
    creds.write_text(
        "ocpvirt:\n  token: dummy\n  namespace: lab-other\n",
        encoding="utf-8",
    )
    env = load_env_context(
        ROOT / "deployments/infra/scale/scale-ocpvirt-ces.yaml",
        env_name="cred-ns",
        configuration=cfg_path,
        credentials=creds,
    )
    assert env.clusters["scale-1"].infra_profile == "lab-other"


def test_ocpvirt_namespace_cli_beats_credentials(tmp_path: Path) -> None:
    import copy

    import yaml

    from framework.context.loader import load_profiles

    cfg = copy.deepcopy(load_profiles(ROOT / "configs/configuration.yaml"))
    base = cfg["ocpvirt"]["rdu3_ceph_core"]
    cfg["ocpvirt"]["lab-cli"] = dict(base)
    cfg["ocpvirt"]["lab-creds"] = dict(base)
    cfg_path = tmp_path / "configuration.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    creds = tmp_path / "credentials.yaml"
    creds.write_text(
        "ocpvirt:\n  token: dummy\n  namespace: lab-creds\n",
        encoding="utf-8",
    )
    env = load_env_context(
        ROOT / "deployments/infra/scale/scale-ocpvirt-ces.yaml",
        env_name="cli-ns",
        configuration=cfg_path,
        credentials=creds,
        ocpvirt_namespace="lab-cli",
    )
    assert env.clusters["scale-1"].infra_profile == "lab-cli"


def test_ocpvirt_namespace_rejects_ibm_context() -> None:
    import pytest

    from framework.context.errors import ContextError

    with pytest.raises(ContextError, match="ocpvirt-namespace"):
        load_env_context(
            ROOT / "deployments/infra/scale/scale-ibm-vpc-ces.yaml",
            env_name="bad-ns",
            configuration=ROOT / "configs/configuration.yaml",
            credentials=None,
            ocpvirt_namespace="lab-other",
        )


def test_validate_shipped_configs_includes_ocpvirt() -> None:
    validate_shipped_configs(ROOT)


def test_ocpvirt_dry_run_deploy(tmp_path: Path) -> None:
    env = load_env_context(
        ROOT / "deployments/infra/scale/scale-ocpvirt-ces.yaml",
        env_name="dry-ocp",
        configuration=ROOT / "configs/configuration.yaml",
        credentials=write_test_credentials(tmp_path),
        installer_export="nfs.lab.example:/export/scale",
    )
    manifest = deploy_environment(env, work_dir=tmp_path, dry_run=True)
    assert manifest.is_file()
