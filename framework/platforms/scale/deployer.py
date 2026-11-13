"""Scale platform deploy and teardown drivers."""

from __future__ import annotations

import logging
from dataclasses import replace
from pathlib import Path

from framework.context.models import ClusterSpec, EnvContext
from framework.context.run_manifest import env_work_root, write_run_manifest
from helpers.ssh import CommandRunner, ParamikoRunner, RecordingRunner
from library.ibmcloud.fake import FakeCloudProvider
from library.ibmcloud.provider import CloudProvider
from library.ibmcloud.vpc_api import IbmVpcProvider
from workflows.infra.ibm_cloud.provision import apply_endpoints, provision_cluster
from workflows.infra.ibm_cloud.teardown import teardown_infra
from workflows.scale.bootstrap import prepare_nodes, stage_installer
from workflows.scale.toolkit import execute_toolkit

logger = logging.getLogger(__name__)


def deploy_environment(
    env: EnvContext,
    *,
    work_dir: Path,
    provider: CloudProvider | None = None,
    runner: CommandRunner | None = None,
    dry_run: bool = False,
    ssh_private_key: str = "",
) -> Path:
    """Provision VSIs, install Scale, run the toolkit, and write run.yaml."""
    if len(env.clusters) != 1:
        raise ValueError("v1 deploy supports exactly one cluster per context")
    cluster_id = next(iter(env.clusters))
    spec = env.clusters[cluster_id]
    if dry_run:
        spec.installer = _stub_installer(spec.installer)
    cloud = provider or _default_provider(spec, dry_run=dry_run)
    key = ssh_private_key or str(spec.resolved.get("ssh_private_key") or "")
    ssh = runner or _default_runner(key, dry_run=dry_run)

    provisioned = provision_cluster(env, cluster_id, cloud)
    apply_endpoints(spec, provisioned)
    prepare_nodes(spec, ssh)
    stage_installer(spec, ssh)
    execute_toolkit(spec, ssh)

    root = env_work_root(work_dir, env.env_name)
    manifest = root / "run.yaml"
    write_run_manifest(
        manifest,
        env_name=env.env_name,
        context_path=env.context_path,
        provisioned=provisioned,
        protocols=spec.ces.protocols,
        filesystem_mount=spec.filesystem.mount,
    )
    logger.info("Wrote run manifest %s", manifest)
    return manifest


def teardown_environment(
    env_name: str,
    *,
    level: str,
    provider: CloudProvider | None = None,
    dry_run: bool = False,
    ibm: dict | None = None,
    os_cfg: dict | None = None,
    api_key: str = "",
) -> None:
    """Tear down by level. `all` deletes IBM resources named with the env prefix."""
    if level in {"ces", "scale"}:
        logger.warning(
            "Level %s requires a live Scale cluster; only logging for now. "
            "Use --level all to delete IBM Cloud resources.",
            level,
        )
        return
    cloud = provider or (
        FakeCloudProvider() if dry_run else IbmVpcProvider(ibm or {}, os_cfg or {}, api_key)
    )
    teardown_infra(env_name, cloud)


def _stub_installer(package):
    location = package.location or "nfs.example:/export/storage-scale"
    filename = package.filename or "Storage_Scale_Developer-stub-install"
    return replace(package, location=location, filename=filename)


def _default_provider(spec: ClusterSpec, *, dry_run: bool) -> CloudProvider:
    if dry_run:
        return FakeCloudProvider()
    ibm = spec.resolved.get("ibm_cloud")
    os_cfg = spec.resolved.get("os")
    if not isinstance(ibm, dict) or not isinstance(os_cfg, dict):
        raise ValueError("resolved ibm_cloud and os profiles are required")
    api_key = str(spec.resolved.get("api_key") or "")
    if not api_key:
        raise ValueError(
            "IBM Cloud api_key missing; copy accounts.ibm_qe.ibmcloud.api_key "
            "into configs/credentials.yaml"
        )
    return IbmVpcProvider(ibm, os_cfg, api_key)


def _default_runner(ssh_private_key: str, *, dry_run: bool) -> CommandRunner:
    if dry_run:
        return RecordingRunner()
    key = ssh_private_key or str(Path("~/.ssh/id_rsa").expanduser())
    return ParamikoRunner(key)
