"""Walk a ClusterSpec with documented spectrumscale verbs."""

from __future__ import annotations

from framework.context.models import ClusterSpec
from framework.context.nsd import build_nsds
from framework.context.validate import require_endpoints
from helpers.ssh import CommandRunner
from library.scale.mm import MmGetCluster
from library.scale.spectrumscale import SpectrumScale


def execute_toolkit(spec: ClusterSpec, runner: CommandRunner) -> None:
    """Run the installation-toolkit sequence. Endpoints must already be filled in."""
    require_endpoints(spec)
    admin = spec.admin_node()
    scale = SpectrumScale(runner, admin.private_ip)
    cluster = MmGetCluster(runner, admin.private_ip)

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
    scale.deploy()
    scale.nsd_list()
    scale.filesystem_list()
    scale.config_gpfs_list()
    cluster.query()
