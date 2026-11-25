"""Walk a ClusterSpec with documented spectrumscale verbs."""

from __future__ import annotations

import logging

from framework.context.models import ClusterSpec
from framework.context.nsd import build_nsds
from framework.context.validate import require_endpoints
from helpers.ssh import CommandRunner
from library.scale.mm import MmChfs, MmGetCluster, MmLsFs, MmRestripeFs
from library.scale.paths import resolve_mm_binary, resolve_spectrumscale
from library.scale.spectrumscale import SpectrumScale
from workflows.scale.ces_address_pin import pin_ces_addresses_to_vpc_layout
from workflows.scale.ces_enable_recover import (
    is_ces_env_lock_failure,
    recover_ces_protocols_after_lock,
)
from workflows.scale.ces_s3_setup import setup_ces_s3

logger = logging.getLogger(__name__)


def execute_toolkit(spec: ClusterSpec, runner: CommandRunner) -> None:
    """Run the installation-toolkit sequence. Endpoints must already be filled in."""
    require_endpoints(spec)
    admin = spec.admin_node()
    # Absolute paths: each SSH call is a new login shell without prior PATH exports.
    scale_bin = resolve_spectrumscale(runner, admin.private_ip)
    scale = SpectrumScale(runner, admin.private_ip, binary=scale_bin)

    logger.info("Running spectrumscale setup on %s", admin.name)
    scale.setup(admin.private_ip, storesecret=True)
    for node in spec.nodes:
        scale.node_add(node.name, node.roles)
    if spec.ces.protocols:
        scale.config_protocols(export_ips=list(spec.ces.addresses))
    scale.config_gpfs(spec.resolved_cluster_name())
    for nsd in build_nsds(spec):
        scale.nsd_add(
            primary=nsd.primary,
            secondary=nsd.secondary,
            device=nsd.device,
            filesystem=nsd.filesystem,
            failure_group=nsd.failure_group,
            usage=nsd.usage,
        )
    scale.config_protocols(filesystem=spec.filesystem.name, mount=spec.filesystem.mount)
    for protocol in spec.ces.protocols:
        scale.enable(protocol)
    scale.callhome_disable()
    scale.config_perfmon()
    scale.node_list()
    scale.install(precheck=True)
    scale.install()
    scale.deploy(precheck=True)
    _deploy_with_ces_lock_recovery(spec, runner, scale, admin.private_ip)
    # Keep CES IPs on the same protocol nodes as VPC secondaries (lab static bind).
    if spec.ces.addresses:
        pin_ces_addresses_to_vpc_layout(spec, runner, admin.private_ip)
    if "s3" in spec.ces.protocols:
        setup_ces_s3(spec, runner, admin.private_ip)
    # Toolkit create defaults to replica 1; apply FilesystemSpec after the FS exists.
    _apply_filesystem_replicas(spec, runner, admin.private_ip)
    scale.nsd_list()
    scale.filesystem_list()
    scale.config_gpfs_list()
    # Resolve after install/deploy: /usr/lpp/mmfs/bin is empty before packages land.
    # Prefer mmlscluster (Scale 6.x); mmgetcluster is often absent.
    mm_bin = resolve_mm_binary(runner, admin.private_ip, "mmlscluster")
    MmGetCluster(runner, admin.private_ip, binary=mm_bin).query()


def _apply_filesystem_replicas(spec: ClusterSpec, runner: CommandRunner, host: str) -> None:
    """
    Set default data/metadata replicas from context after ``spectrumscale deploy``.

    Max replicas are fixed at FS create (toolkit usually sets max=2). ``mmchfs``
    changes defaults; ``mmrestripefs -R`` applies them to existing files.
    """
    data = spec.filesystem.data_replicas
    metadata = spec.filesystem.metadata_replicas
    fs_name = spec.filesystem.name
    if data == 1 and metadata == 1:
        logger.info(
            "Filesystem %s: context replicas are 1/1 (toolkit default); skipping mmchfs",
            fs_name,
        )
        return

    chfs_bin = resolve_mm_binary(runner, host, "mmchfs")
    restripe_bin = resolve_mm_binary(runner, host, "mmrestripefs")
    lsfs_bin = resolve_mm_binary(runner, host, "mmlsfs")
    logger.info(
        "Applying filesystem replicas on %s: data=%s metadata=%s",
        fs_name,
        data,
        metadata,
    )
    MmChfs(runner, host, binary=chfs_bin).set_replicas(fs_name, data=data, metadata=metadata)
    MmRestripeFs(runner, host, binary=restripe_bin).apply_replication(fs_name)
    shown = MmLsFs(runner, host, binary=lsfs_bin).show_replicas(fs_name)
    logger.info("Filesystem %s replica settings after apply:\n%s", fs_name, shown.strip())


def _deploy_with_ces_lock_recovery(
    spec: ClusterSpec,
    runner: CommandRunner,
    scale: SpectrumScale,
    host: str,
) -> None:
    """Run ``spectrumscale deploy``; on CES mmfsEnvLock enable failure, recover via mmces."""
    try:
        scale.deploy()
    except RuntimeError as exc:
        if not is_ces_env_lock_failure(exc):
            raise
        recover_ces_protocols_after_lock(spec, runner, host, original=exc)
