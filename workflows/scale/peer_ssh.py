"""Passwordless SSH from the Scale admin node to every peer (used by prepare_nodes)."""

from __future__ import annotations

import logging

from framework.context.models import ClusterSpec, NodeSpec
from helpers.parallel import run_parallel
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
    run_parallel(
        peers,
        lambda node: _prepare_peer(node, pubkey, hosts_ensure, runner),
        label=lambda node: node.name,
        what="Admin pubkey and /etc/hosts",
    )

    _seed_known_hosts(admin.private_ip, peers, runner)
    targets = _verify_targets(admin, peers)
    run_parallel(
        targets,
        lambda item: _verify_one(admin.private_ip, item[0], item[1], runner),
        label=lambda item: f"{item[0]} via {item[1]}",
        what="Admin SSH verify",
    )
    logger.info("Admin SSH ready from %s to all Scale peers", admin.name)


def _prepare_peer(
    node: NodeSpec,
    pubkey: str,
    hosts_ensure: str,
    runner: CommandRunner,
) -> None:
    _install_pubkey(node.private_ip, pubkey, runner)
    if hosts_ensure:
        runner.run(
            node.private_ip,
            ["bash", "-lc", f"touch /etc/hosts && {hosts_ensure}"],
        )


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


def _verify_targets(
    admin: NodeSpec,
    peers: list[NodeSpec],
) -> list[tuple[str, str]]:
    targets: list[tuple[str, str]] = []
    for node in peers:
        if node.id == admin.id:
            continue
        targets.append((node.name, node.private_ip))
        if node.name and node.name != node.private_ip:
            targets.append((node.name, node.name))
    return targets


def _verify_one(
    admin_ip: str,
    peer_name: str,
    target: str,
    runner: CommandRunner,
) -> None:
    logger.info("Verifying admin SSH to %s (%s)", peer_name, target)
    runner.run(
        admin_ip,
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
