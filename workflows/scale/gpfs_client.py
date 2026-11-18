"""Join dedicated Scale-client VSIs and mount the filesystem over GPFS."""

from __future__ import annotations

import logging

from framework.context.models import ClusterSpec, NodeSpec
from helpers.parallel import run_parallel
from helpers.ssh import CommandRunner
from library.ibmcloud.types import ProvisionedCluster, ProvisionedNode
from library.os.prereqs import prereq_packages
from library.scale.paths import resolve_mm_binary, resolve_spectrumscale
from library.scale.spectrumscale import SpectrumScale
from workflows.scale.peer_ssh import ensure_mesh_ssh
from workflows.scale.subscription import ensure_subscription_on_hosts

logger = logging.getLogger(__name__)


def join_gpfs_clients(
    spec: ClusterSpec,
    provisioned: ProvisionedCluster,
    runner: CommandRunner,
) -> None:
    """
    Install Scale client packages on ``access: gpfs`` VSIs, add them to the
    cluster, and mount the filesystem.

    Protocol clients (``access: protocol``) are left alone for CES NFS/SMB.
    """
    gpfs_clients = [node for node in provisioned.clients if node.role == "gpfs-client"]
    if not gpfs_clients:
        logger.info("No access=gpfs clients; skipping Scale client join")
        return

    admin = spec.admin_node()
    scale_nodes = [node for node in spec.nodes if node.private_ip]
    client_specs = [_as_node_spec(client) for client in gpfs_clients]

    logger.info(
        "Joining %s Scale client VSI(s) for POSIX GPFS access",
        len(gpfs_clients),
    )
    # RHSM + prereqs on gpfs clients (same package set as Scale nodes).
    ensure_subscription_on_hosts(
        spec,
        runner,
        [(client.name, client.private_ip) for client in gpfs_clients if client.private_ip],
    )
    kernel = runner.run(admin.private_ip, ["uname", "-r"]).strip()
    packages = list(prereq_packages(kernel))
    run_parallel(
        client_specs,
        lambda node: _install_prereqs(node, runner, packages),
        label=lambda node: node.name,
        what="GPFS client prerequisite install",
    )

    # Mesh SSH among Scale nodes + gpfs clients (toolkit install needs peer reachability).
    ensure_mesh_ssh(
        [*scale_nodes, *client_specs],
        runner,
        key_donor=admin,
    )

    scale_bin = resolve_spectrumscale(runner, admin.private_ip)
    scale = SpectrumScale(runner, admin.private_ip, binary=scale_bin)
    for client in gpfs_clients:
        logger.info("spectrumscale node add (client) %s", client.name)
        scale.node_add(client.name, roles=())
    # Install/deploy picks up newly added client definitions.
    logger.info("spectrumscale install/deploy for new Scale client node(s)")
    scale.install(precheck=True)
    scale.install()
    scale.deploy(precheck=True)
    scale.deploy()

    mount = spec.filesystem.mount
    for client in gpfs_clients:
        _ensure_mounted(runner, client, mount, filesystem=spec.filesystem.name)


def _as_node_spec(client: ProvisionedNode) -> NodeSpec:
    return NodeSpec(
        id=client.node_id,
        roles=(),
        failure_group=1,
        volumes=(),
        hostname=client.name,
        private_ip=client.private_ip,
    )


def _install_prereqs(node: NodeSpec, runner: CommandRunner, packages: list[str]) -> None:
    logger.info(
        "GPFS client prereqs on %s (%s): nfs-utils + %s packages",
        node.name,
        node.private_ip,
        len(packages),
    )
    runner.run(node.private_ip, ["dnf", "install", "-y", "nfs-utils", *packages])


def _ensure_mounted(
    runner: CommandRunner,
    client: ProvisionedNode,
    mount: str,
    *,
    filesystem: str,
) -> None:
    """Mount the filesystem on the client if not already mounted at ``mount``."""
    check = runner.run(
        client.private_ip,
        ["bash", "-lc", f"mountpoint -q {mount} && echo mounted || echo missing"],
    )
    if "mounted" in check:
        logger.info("GPFS already mounted at %s on %s", mount, client.name)
        return
    logger.info("mmount %s on Scale client %s (%s)", filesystem, client.name, client.private_ip)
    client_mmount = resolve_mm_binary(runner, client.private_ip, "mmount")
    runner.run(client.private_ip, [client_mmount, filesystem, mount])
    verify = runner.run(
        client.private_ip,
        ["bash", "-lc", f"mountpoint -q {mount} && echo mounted || echo missing"],
    )
    if "mounted" not in verify:
        raise RuntimeError(
            f"Scale client {client.name}: {mount} not mounted after mmount {filesystem}"
        )
