"""Default continue/reuse vs --fresh tear-down-then-create."""

from __future__ import annotations

from pathlib import Path

from cli.args import parse_args
from framework.context.loader import ROOT, load_env_context
from framework.platforms.scale.deployer import deploy_environment
from helpers.ssh import RecordingRunner
from library.ibmcloud.fake import FakeCloudProvider
from tests.unit.support import write_test_credentials
from workflows.infra.ibm_cloud.provision import provision_cluster

HA = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces.yaml"


def test_default_reuses_existing_vsi_names() -> None:
    env = load_env_context(HA, env_name="cont")
    cloud = FakeCloudProvider()
    first = provision_cluster(env, "scale-1", cloud, reuse=True)
    n1_id = first.nodes[0].instance_id
    second = provision_cluster(env, "scale-1", cloud, reuse=True)
    assert second.nodes[0].instance_id == n1_id
    assert len(cloud.instances) == 5


def test_fresh_deploy_deletes_then_recreates(tmp_path: Path) -> None:
    env = load_env_context(
        HA,
        env_name="fresh",
        credentials=write_test_credentials(tmp_path),
        installer_export="nfs.lab.example:/export/scale",
    )
    cloud = FakeCloudProvider()
    provision_cluster(env, "scale-1", cloud, reuse=False)
    assert cloud.instances
    old_ids = set(cloud.instances)
    runner = RecordingRunner()
    deploy_environment(
        env,
        work_dir=tmp_path,
        provider=cloud,
        runner=runner,
        dry_run=True,
        fresh=True,
    )
    assert cloud.deleted_instances
    assert set(cloud.instances) != old_ids or cloud.deleted_instances
    assert len(cloud.instances) == 5


def test_cli_parses_fresh() -> None:
    args = parse_args(
        [
            "deploy",
            "--context",
            str(HA),
            "--env-name",
            "unit",
            "--dry-run",
            "--fresh",
            "--installer-export",
            "nfs.lab.example:/export/scale",
        ]
    )
    assert args.fresh is True
    assert args.dry_run is True
