"""Shipped contexts load, and replica 2 is rejected without two failure groups."""

from __future__ import annotations

from pathlib import Path

import pytest

from framework.context.errors import ContextError
from framework.context.loader import ROOT, load_env_context, validate_shipped_configs
from framework.context.nsd import build_nsds

HA = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces.yaml"
CES_S3 = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces-s3.yaml"
SMALL = ROOT / "deployments/infra/scale/scale-ibm-vpc.yaml"


def test_shipped_configs_validate() -> None:
    validate_shipped_configs(ROOT)


def test_ibm_profile_uses_the_interop_lab() -> None:
    env = load_env_context(HA, env_name="unit")
    ibm = env.clusters["scale-1"].resolved["ibm_cloud"]
    assert isinstance(ibm, dict)
    assert ibm["region"] == "eu-de"
    assert ibm["resource_group"] == "qe"
    assert ibm["vpc_name"] == "vpc-rgw"
    assert ibm["subnet_name"] == "sn-rgw-eu-de-1"
    assert ibm["security_group"] == "sg-rgw"
    assert ibm["ssh_key_names"] == ["ceph-qe-sa", "ceph-qe-sa-svc"]
    assert ibm["credential_profile"] == "ibm_qe"
    os_cfg = env.clusters["scale-1"].resolved["os"]
    assert isinstance(os_cfg, dict)
    assert os_cfg["image_name"] == "rhel-98-server-amd64-kvm"
    assert os_cfg["image_resource_group"] == "qe"
    assert os_cfg["minor"] == 8


def test_ha_context_shape() -> None:
    env = load_env_context(HA, env_name="unit")
    spec = env.clusters["scale-1"]
    assert spec.filesystem.data_replicas == 2
    assert spec.filesystem.nsd_access == "local"
    assert len(spec.protocol_nodes()) == 3
    assert spec.ces.address_count == 3
    gui = [node.id for node in spec.nodes if "gui" in {role.value for role in node.roles}]
    assert gui == ["n4"]
    assert env.clients["client-1"].protocols == ("nfs", "smb")
    assert env.clients["client-1"].access == "protocol"
    assert env.clients["gpfs-client-1"].access == "gpfs"
    nsds = build_nsds(spec)
    assert len(nsds) == 9
    assert all(not item.secondary for item in nsds)


def test_ces_s3_dedicated_protocol_nodes() -> None:
    env = load_env_context(CES_S3, env_name="unit")
    spec = env.clusters["scale-1"]
    assert spec.ces.protocols == ("s3",)
    assert spec.ces.address_count == 2
    protocol = [node.id for node in spec.protocol_nodes()]
    assert protocol == ["p1", "p2"]
    for node in spec.protocol_nodes():
        assert "nsd" not in {role.value for role in node.roles}
    assert env.clients["client-1"].protocols == ("s3",)


def test_small_context_has_one_protocol_node() -> None:
    env = load_env_context(SMALL, env_name="unit")
    spec = env.clusters["scale-1"]
    assert spec.filesystem.data_replicas == 1
    assert spec.filesystem.nsd_access == "local"
    assert len(spec.protocol_nodes()) == 1


def test_replica_two_requires_two_failure_groups() -> None:
    env = load_env_context(SMALL, env_name="unit")
    spec = env.clusters["scale-1"]
    spec.filesystem.data_replicas = 2
    with pytest.raises(ContextError, match="two failure groups"):
        spec.validate()


def test_shared_nsd_access_sets_secondary() -> None:
    env = load_env_context(HA, env_name="unit")
    spec = env.clusters["scale-1"]
    for index, node in enumerate(spec.nodes, start=11):
        node.hostname = f"scale-n{node.id[-1]}"
        node.private_ip = f"10.0.0.{index}"
    spec.filesystem.nsd_access = "shared"
    nsds = build_nsds(spec)
    assert nsds
    assert all(item.secondary for item in nsds)
    assert nsds[0].primary == "scale-n1"
    assert nsds[0].secondary == "scale-n2"


def test_shared_nsd_access_requires_partner_failure_group() -> None:
    env = load_env_context(SMALL, env_name="unit")
    spec = env.clusters["scale-1"]
    spec.filesystem.nsd_access = "shared"
    with pytest.raises(ContextError, match="nsd_access is 'shared'"):
        spec.validate()


def test_unknown_nsd_access_is_rejected(tmp_path: Path) -> None:
    text = HA.read_text(encoding="utf-8").replace("nsd_access: local", "nsd_access: bogus")
    context = tmp_path / "bad-access.yaml"
    context.write_text(text, encoding="utf-8")
    with pytest.raises(ContextError, match="nsd_access"):
        load_env_context(context, env_name="unit")


def test_unknown_profile_is_rejected(tmp_path: Path) -> None:
    text = (HA.read_text(encoding="utf-8")).replace("qe_eu_scale", "missing-profile")
    context = tmp_path / "bad.yaml"
    context.write_text(text, encoding="utf-8")
    with pytest.raises(ContextError, match="unknown ibm_cloud profile"):
        load_env_context(context, env_name="unit")
