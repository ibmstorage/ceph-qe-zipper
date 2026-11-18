"""Provision and tear down against FakeCloudProvider."""

from __future__ import annotations

from pathlib import Path

from framework.context.loader import ROOT, load_env_context
from framework.platforms.scale.deployer import deploy_environment, teardown_environment
from helpers.ssh import RecordingRunner
from library.ibmcloud.fake import FakeCloudProvider
from tests.unit.support import write_test_credentials
from workflows.infra.ibm_cloud.provision import apply_endpoints, provision_cluster
from workflows.infra.ibm_cloud.teardown import teardown_infra
from workflows.scale.bootstrap import stage_installer

HA = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces.yaml"


def test_provision_creates_nodes_clients_and_ces_ips() -> None:
    env = load_env_context(HA, env_name="prov")
    cloud = FakeCloudProvider()
    provisioned = provision_cluster(env, "scale-1", cloud)
    assert len(provisioned.nodes) == 4
    assert len(provisioned.clients) == 2
    assert {c.role for c in provisioned.clients} == {"client", "gpfs-client"}
    assert len(provisioned.ces_addresses) == 3
    assert all(node.private_ip for node in provisioned.nodes)
    assert provisioned.nodes[0].devices == ("/dev/vdb", "/dev/vdc", "/dev/vdd")
    # CES reserved IPs bound as VPC secondaries on protocol nodes (n1/n2/n3).
    assert len(cloud.secondary_ip_binds) == 3
    assert len(cloud.ip_spoofing_enabled) == 3


def test_apply_endpoints_fills_cluster_spec() -> None:
    env = load_env_context(HA, env_name="endpoints")
    cloud = FakeCloudProvider()
    provisioned = provision_cluster(env, "scale-1", cloud)
    spec = env.clusters["scale-1"]
    apply_endpoints(spec, provisioned)
    assert spec.admin_node().private_ip
    assert len(spec.ces.addresses) == 3
    assert all(volume.device for node in spec.nodes for volume in node.volumes)


def test_teardown_deletes_prefixed_resources() -> None:
    env = load_env_context(HA, env_name="tear")
    cloud = FakeCloudProvider()
    provision_cluster(env, "scale-1", cloud)
    assert cloud.instances
    teardown_infra("tear", cloud)
    assert not cloud.instances
    assert not cloud.reserved_ips


def test_deploy_environment_dry_path(tmp_path: Path) -> None:
    env = load_env_context(
        HA,
        env_name="full",
        credentials=write_test_credentials(tmp_path),
        installer_export="nfs.lab.example:/export/scale",
    )
    cloud = FakeCloudProvider()
    runner = RecordingRunner()
    manifest = deploy_environment(
        env,
        work_dir=tmp_path,
        provider=cloud,
        runner=runner,
        dry_run=True,
    )
    assert manifest.is_file()
    assert any(call[1] and str(call[1][0]).endswith("spectrumscale") for call in runner.calls)
    teardown_environment("full", level="all", provider=cloud)
    assert not cloud.instances


def test_local_installer_is_uploaded_to_the_admin_node(tmp_path: Path) -> None:
    installer = tmp_path / "Storage_Scale_Advanced-6.0.1.2-x86_64-Linux-install"
    installer.write_text("stub", encoding="utf-8")
    env = load_env_context(HA, env_name="local-install", installer_export=str(installer))
    spec = env.clusters["scale-1"]
    spec.admin_node().private_ip = "10.0.0.14"
    runner = RecordingRunner()
    stage_installer(spec, runner)
    remote = f"/root/DOWNLOAD_STORAGE_SCALE/INSTALLER_PATH/{installer.name}"
    assert runner.uploads == [("10.0.0.14", str(installer), remote)]
