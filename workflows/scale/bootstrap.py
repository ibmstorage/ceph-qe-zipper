"""OS prerequisites, peer SSH keys, and Scale silent installer on the admin node."""

from __future__ import annotations

import logging

from framework.context.installer import InstallerSpec, local_installer_file
from framework.context.models import ClusterSpec
from helpers.ssh import CommandRunner
from library.os.prereqs import prereq_packages

logger = logging.getLogger(__name__)


def prepare_nodes(spec: ClusterSpec, runner: CommandRunner) -> None:
    """Install prerequisites on every Scale node and open passwordless SSH from admin."""
    admin = spec.admin_node()
    kernel = runner.run(admin.private_ip, ["uname", "-r"]).strip()
    packages = list(prereq_packages(kernel))
    for node in spec.nodes:
        logger.info("Installing Scale prerequisites on %s", node.name)
        runner.run(node.private_ip, ["dnf", "install", "-y", "nfs-utils", *packages])
    _ensure_peer_ssh(spec, runner)


def stage_installer(spec: ClusterSpec, runner: CommandRunner) -> None:
    """Copy the silent installer onto the admin node and run it."""
    admin = spec.admin_node()
    package = spec.installer
    _require_location(package)
    work = "/root/DOWNLOAD_STORAGE_SCALE"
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

    runner.run(
        admin.private_ip,
        [
            "bash",
            "-lc",
            (
                f"cd {work} && "
                "INSTALLER=$(ls INSTALLER_PATH/ --ignore='*.md5' --ignore='*.README' "
                "--ignore='*.pgp' | head -1) && "
                "chmod +x INSTALLER_PATH/$INSTALLER && "
                "./INSTALLER_PATH/$INSTALLER --silent && "
                "export PATH=$PATH:$(readlink -f /usr/lpp/mmfs/*/ansible-toolkit) && "
                "command -v spectrumscale"
            ),
        ],
    )


def _ensure_peer_ssh(spec: ClusterSpec, runner: CommandRunner) -> None:
    admin = spec.admin_node()
    runner.run(
        admin.private_ip,
        [
            "bash",
            "-lc",
            "test -f /root/.ssh/id_rsa || ssh-keygen -t rsa -N '' -f /root/.ssh/id_rsa",
        ],
    )
    pubkey = runner.run(admin.private_ip, ["cat", "/root/.ssh/id_rsa.pub"]).strip()
    for node in spec.nodes:
        if node.id == admin.id:
            continue
        runner.run(
            node.private_ip,
            [
                "bash",
                "-lc",
                f"mkdir -p /root/.ssh && grep -qxF '{pubkey}' /root/.ssh/authorized_keys "
                f"|| echo '{pubkey}' >> /root/.ssh/authorized_keys",
            ],
        )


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
