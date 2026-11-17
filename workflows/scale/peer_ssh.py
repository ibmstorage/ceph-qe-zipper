"""Passwordless SSH from the Scale admin node to every peer (used by prepare_nodes)."""

from __future__ import annotations

import logging

from framework.context.models import ClusterSpec, NodeSpec
from helpers.ssh import CommandRunner

logger = logging.getLogger(__name__)


def ensure_admin_ssh(spec: ClusterSpec, runner: CommandRunner) -> None:
    """Install admin key on all Scale nodes, sync hosts/known_hosts, verify BatchMode SSH."""
    admin = spec.admin_node()
    peers = [node for node in spec.nodes if node.private_ip]
    if not peers:
        raise RuntimeError(
            f"{spec.cluster_id}: no node private_ip set; hydrate from run.yaml or provision first"
        )
    if not admin.private_ip:
        raise RuntimeError(f"{admin.name}: admin private_ip is empty")

    logger.info(
        "Ensuring admin SSH from %s to %s peer(s)",
        admin.name,
        len([node for node in peers if node.id != admin.id]),
    )
    _ensure_admin_key(admin.private_ip, admin.name, runner)
    pubkey = runner.run(admin.private_ip, ["cat", "/root/.ssh/id_rsa.pub"]).strip()
    if not pubkey:
        raise RuntimeError(f"{admin.name}: empty /root/.ssh/id_rsa.pub")

    host_entries = [
        f"{node.private_ip} {node.name}" for node in peers if node.private_ip and node.name
    ]
    hosts_ensure = " && ".join(
        f"grep -qxF '{entry}' /etc/hosts || echo '{entry}' >> /etc/hosts" for entry in host_entries
    )
    for node in peers:
        _install_pubkey(node.private_ip, pubkey, runner)
        if hosts_ensure:
            runner.run(
                node.private_ip,
                ["bash", "-lc", f"touch /etc/hosts && {hosts_ensure}"],
            )

    _seed_known_hosts(admin.private_ip, peers, runner)
    _verify_admin_to_peers(admin, peers, runner)
    logger.info("Admin SSH ready from %s to all Scale peers", admin.name)


def _ensure_admin_key(admin_ip: str, admin_name: str, runner: CommandRunner) -> None:
    runner.run(
        admin_ip,
        [
            "bash",
            "-lc",
            "mkdir -p /root/.ssh && chmod 700 /root/.ssh && "
            "test -f /root/.ssh/id_rsa || ssh-keygen -t rsa -N '' -f /root/.ssh/id_rsa && "
            "chmod 600 /root/.ssh/id_rsa /root/.ssh/id_rsa.pub",
        ],
    )
    logger.debug("Admin SSH key present on %s", admin_name)


def _install_pubkey(host: str, pubkey: str, runner: CommandRunner) -> None:
    runner.run(
        host,
        [
            "bash",
            "-lc",
            "mkdir -p /root/.ssh && chmod 700 /root/.ssh && "
            "touch /root/.ssh/authorized_keys && chmod 600 /root/.ssh/authorized_keys && "
            f"grep -qxF '{pubkey}' /root/.ssh/authorized_keys || "
            f"echo '{pubkey}' >> /root/.ssh/authorized_keys",
        ],
    )


def _seed_known_hosts(
    admin_ip: str,
    peers: list[NodeSpec],
    runner: CommandRunner,
) -> None:
    # Avoid first-login host-key prompts when spectrumscale SSHs by IP or name.
    ip_list = " ".join(node.private_ip for node in peers)
    name_list = " ".join(node.name for node in peers if node.name)
    runner.run(
        admin_ip,
        [
            "bash",
            "-lc",
            "mkdir -p /root/.ssh && chmod 700 /root/.ssh && "
            "printf '%s\\n' "
            "'Host *' "
            "'  StrictHostKeyChecking accept-new' "
            "'  UserKnownHostsFile /root/.ssh/known_hosts' "
            "'  LogLevel ERROR' "
            "> /root/.ssh/config && chmod 600 /root/.ssh/config && "
            f"ssh-keyscan -T 5 -H {ip_list} {name_list} >> /root/.ssh/known_hosts 2>/dev/null || true",
        ],
    )


def _verify_admin_to_peers(
    admin: NodeSpec,
    peers: list[NodeSpec],
    runner: CommandRunner,
) -> None:
    for node in peers:
        if node.id == admin.id:
            continue
        targets = [node.private_ip]
        if node.name and node.name != node.private_ip:
            targets.append(node.name)
        for target in targets:
            logger.info("Verifying admin SSH to %s (%s)", node.name, target)
            runner.run(
                admin.private_ip,
                [
                    "ssh",
                    "-o",
                    "BatchMode=yes",
                    "-o",
                    "ConnectTimeout=15",
                    "-o",
                    "StrictHostKeyChecking=accept-new",
                    f"root@{target}",
                    "true",
                ],
            )
