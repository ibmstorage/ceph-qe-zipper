"""OS prerequisites, peer SSH keys, and Scale silent installer on the admin node."""

from __future__ import annotations

import logging

from framework.context.installer import InstallerSpec, local_installer_file
from framework.context.models import ClusterSpec, NodeSpec
from helpers.parallel import run_parallel
from helpers.ssh import CommandRunner
from library.os.prereqs import prereq_packages
from library.scale.paths import resolve_spectrumscale
from workflows.scale.peer_ssh import ensure_mesh_ssh_for_cluster
from workflows.scale.subscription import ensure_subscription

logger = logging.getLogger(__name__)


def prepare_nodes(spec: ClusterSpec, runner: CommandRunner) -> None:
    """Install prerequisites on every Scale node and open passwordless SSH from admin.

    Corresponds to Install_IBM_Scale.md step 3 (build/runtime packages) plus peer SSH.
    """
    ensure_subscription(spec, runner)
    admin = spec.admin_node()
    kernel = runner.run(admin.private_ip, ["uname", "-r"]).strip()
    packages = list(prereq_packages(kernel))
    nodes = [node for node in spec.nodes if node.private_ip]
    logger.info(
        "=== Install_IBM_Scale.md step 3: OS prerequisites "
        "(kernel=%s, packages=%s) on %s node(s) ===",
        kernel,
        len(packages) + 1,
        len(nodes),
    )
    logger.info("Prerequisite package set: nfs-utils %s", " ".join(packages))
    run_parallel(
        nodes,
        lambda node: _install_prereqs(node, runner, packages),
        label=lambda node: node.name,
        what="Scale prerequisite install",
    )
    logger.info("=== Install_IBM_Scale.md step 3 complete ===")
    ensure_mesh_ssh_for_cluster(spec, runner)


def _install_prereqs(node: NodeSpec, runner: CommandRunner, packages: list[str]) -> None:
    logger.info(
        "Step 3 on %s (%s): dnf install -y nfs-utils + %s packages",
        node.name,
        node.private_ip,
        len(packages),
    )
    try:
        runner.run(node.private_ip, ["dnf", "install", "-y", "nfs-utils", *packages])
    except RuntimeError as exc:
        message = str(exc)
        if (
            "no enabled repositories" in message.lower()
            or "There are no enabled repositories" in message
        ):
            raise RuntimeError(
                f"{node.name}: dnf has no enabled repositories. "
                "For RHEL BYOL images set os.subscription.enabled: true and "
                "credentials rhel_subscription (username+password or "
                "org_id+activation_key), then redeploy."
            ) from exc
        raise
    logger.info("Step 3 on %s: dnf install finished ok", node.name)


def stage_installer(spec: ClusterSpec, runner: CommandRunner) -> None:
    """Copy the silent installer onto the admin node and run it (Install_IBM_Scale.md step 4)."""
    admin = spec.admin_node()
    package = spec.installer
    _require_location(package)
    work = "/root/DOWNLOAD_STORAGE_SCALE"
    logger.info(
        "=== Install_IBM_Scale.md step 4: silent Scale installer on %s (%s) "
        "source=%s location=%s filename=%s ===",
        admin.name,
        admin.private_ip,
        package.source,
        package.location,
        package.filename or "(auto)",
    )
    runner.run(admin.private_ip, ["mkdir", "-p", f"{work}/INSTALLER_PATH"])
    if package.source == "nfs":
        runner.run(admin.private_ip, ["mkdir", "-p", "/mnt/storage-scale"])
        runner.run(
            admin.private_ip,
            ["mount", "-t", "nfs", package.location, "/mnt/storage-scale"],
        )
        src = f"/mnt/storage-scale/{package.filename}" if package.filename else "/mnt/storage-scale"
        if package.filename:
            runner.run(
                admin.private_ip,
                ["cp", src, f"{work}/INSTALLER_PATH/{package.filename}"],
            )
        else:
            runner.run(
                admin.private_ip,
                [
                    "bash",
                    "-lc",
                    f"cp /mnt/storage-scale/* {work}/INSTALLER_PATH/ || true",
                ],
            )
    elif package.source == "http":
        target = package.filename or "scale-installer"
        runner.run(
            admin.private_ip,
            ["curl", "-fL", "-o", f"{work}/INSTALLER_PATH/{target}", package.location],
        )
    elif package.source == "local":
        local_file = local_installer_file(package)
        remote = f"{work}/INSTALLER_PATH/{local_file.name}"
        logger.info("Uploading %s to %s:%s", local_file, admin.private_ip, remote)
        runner.put(admin.private_ip, str(local_file), remote)
    else:
        raise ValueError(f"unsupported installer source {package.source}")

    logger.info("Step 4: running Scale self-extracting installer --silent on %s", admin.name)
    runner.run(
        admin.private_ip,
        [
            "bash",
            "-lc",
            (
                f"cd {work} && "
                "INSTALLER=$(ls INSTALLER_PATH/ --ignore='*.md5' --ignore='*.README' "
                "--ignore='*.pgp' | head -1) && "
                'echo "Selected installer: $INSTALLER" && '
                "chmod +x INSTALLER_PATH/$INSTALLER && "
                "./INSTALLER_PATH/$INSTALLER --silent && "
                'echo "Silent install exit=$?" && '
                "ls -la /usr/lpp/mmfs/*/ansible-toolkit/spectrumscale"
            ),
        ],
    )
    # Do not rely on PATH for later SSH calls; resolve the absolute toolkit binary now.
    toolkit = resolve_spectrumscale(runner, admin.private_ip)
    logger.info("=== Install_IBM_Scale.md step 4 complete; toolkit=%s ===", toolkit)


def _require_location(package: InstallerSpec) -> None:
    if package.build == "dev" and not package.location:
        raise ValueError("dev build requires installer location")
    if package.source in {"nfs", "http", "local"} and not package.location:
        raise ValueError(
            "installer location is empty; set installer_export, credentials "
            "scale_installer, or --installer-export"
        )
    if package.source in {"nfs", "local"} and package.build == "release" and not package.filename:
        raise ValueError("release build requires installer_filename")
