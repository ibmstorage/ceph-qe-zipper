"""Provision progress logging, parallel create, and CLI log flags."""

from __future__ import annotations

from pathlib import Path

from cli.args import parse_args
from framework.context.loader import ROOT, load_env_context
from helpers.logging_setup import configure_logging
from helpers.preflight import log_deploy_plan, preflight_before_provision
from library.ibmcloud.fake import FakeCloudProvider
from workflows.infra.ibm_cloud.provision import provision_cluster

HA = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces.yaml"


def test_parallel_provision_creates_all_hosts() -> None:
    env = load_env_context(HA, env_name="parallel")
    cloud = FakeCloudProvider()
    provisioned = provision_cluster(env, "scale-1", cloud, max_workers=4)
    assert len(provisioned.nodes) == 4
    assert len(provisioned.clients) == 2
    assert len(cloud.instances) == 6


def test_preflight_resolves_cloud_ids(caplog) -> None:
    import logging

    env = load_env_context(
        HA,
        env_name="preflight",
        installer_export="nfs.lab.example:/export/scale",
    )
    cloud = FakeCloudProvider()
    with caplog.at_level(logging.INFO):
        log_deploy_plan(env, "scale-1", dry_run=True)
        ids = preflight_before_provision(
            env,
            "scale-1",
            cloud,
            dry_run=True,
            ssh_private_key="",
        )
    assert ids.zone == "eu-de-1"
    assert any("Deploy plan" in record.message for record in caplog.records)
    assert any("Preflight OK" in record.message for record in caplog.records)


def test_cli_accepts_verbose_and_log_file(tmp_path: Path) -> None:
    log_path = tmp_path / "deploy.log"
    args = parse_args(
        [
            "deploy",
            "--context",
            str(HA),
            "--env-name",
            "unit",
            "--dry-run",
            "--verbose",
            "--log-file",
            str(log_path),
            "--installer-export",
            "nfs.lab.example:/export/scale",
        ]
    )
    assert args.verbose is True
    assert args.log_file == str(log_path)
    configure_logging(verbose=True, log_file=str(log_path))
    assert log_path.is_file()
