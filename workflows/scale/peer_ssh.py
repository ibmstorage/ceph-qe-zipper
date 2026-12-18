"""Full-mesh passwordless SSH among Scale nodes.

Public entry points (safe to call anytime, including after adding a node):

- ``ensure_mesh_ssh(nodes, runner, key_donor=...)`` — operate on an explicit node list
- ``ensure_mesh_ssh_for_cluster(spec, runner)`` — all Scale nodes in a ClusterSpec
- ``ensure_admin_ssh`` — alias of ``ensure_mesh_ssh_for_cluster`` (used by prepare_nodes)

spectrumscale install --precheck requires every protocol/NSD node to reach every
other node without host-key prompts — not only admin → peers.
"""

from __future__ import annotations

import logging
import tempfile
from collections.abc import Sequence
from pathlib import Path

from framework.context.models import ClusterSpec, NodeSpec
from helpers.parallel import run_parallel
from helpers.retry import retry
from helpers.ssh import CommandRunner
from workflows.scale.hosts import ces_host_lines

logger = logging.getLogger(__name__)

# Parallel mesh can stampede sshd (MaxStartups → connection reset at kex),
# especially right after heavy dnf (glibc) on new GPFS clients. Cap workers
# and retry flaky edges so deploy / gpfs-client join stays reliable.
_MESH_VERIFY_MAX_WORKERS = 8
_MESH_VERIFY_ATTEMPTS = 5
_MESH_VERIFY_DELAY_SECONDS = 5.0
_MESH_PREPARE_ATTEMPTS = 5
_MESH_PREPARE_DELAY_SECONDS = 5.0


def ensure_mesh_ssh_for_cluster(spec: ClusterSpec, runner: CommandRunner) -> None:
    """Ensure mesh SSH for every Scale node in ``spec`` (key donor = admin node).

    Also installs CES pool addresses into ``/etc/hosts`` so ``mmces address add``
    can resolve export IPs during ``spectrumscale deploy``.
    """
    admin = spec.admin_node()
    nodes = [node for node in spec.nodes if node.private_ip]
    ensure_mesh_ssh(
        nodes,
        runner,
        key_donor=admin,
        extra_hosts_entries=ces_host_lines(spec.ces.addresses),
    )


def ensure_admin_ssh(spec: ClusterSpec, runner: CommandRunner) -> None:
    """Backward-compatible name for ``ensure_mesh_ssh_for_cluster``."""
    ensure_mesh_ssh_for_cluster(spec, runner)


def ensure_mesh_ssh(
    nodes: Sequence[NodeSpec],
    runner: CommandRunner,
    *,
    key_donor: NodeSpec | None = None,
    extra_hosts_entries: Sequence[str] = (),
) -> None:
    """
    Ensure full-mesh root SSH among ``nodes``.

    Call this after deploy, after fixing SSH, or after adding a node: pass the
    full membership list (existing + new). The shared key is taken from
    ``key_donor`` (default: first node with a private_ip).

    ``extra_hosts_entries`` are additional ``/etc/hosts`` lines (for example CES
    pool ``IP name`` rows) applied on every peer with the node list.
    """
    peers = [node for node in nodes if node.private_ip]
    if not peers:
        raise RuntimeError("ensure_mesh_ssh: no nodes with private_ip")

    donor = key_donor if key_donor is not None else peers[0]
    if not donor.private_ip:
        raise RuntimeError(f"{donor.name}: key donor private_ip is empty")
    if donor.private_ip not in {node.private_ip for node in peers}:
        # Still allow an external donor IP that is already in the mesh / reachable.
        logger.info(
            "Key donor %s (%s) is outside the target node list; using it as key source",
            donor.name,
            donor.private_ip,
        )

    logger.info(
        "Ensuring full-mesh SSH among %s node(s) (shared root key from %s)",
        len(peers),
        donor.name,
    )
    _ensure_key(donor.private_ip, donor.name, runner)
    pubkey = runner.run(donor.private_ip, ["cat", "/root/.ssh/id_rsa.pub"]).strip()
    # secret=True: never stream the private key into Jenkins/console logs.
    privkey = runner.run(donor.private_ip, ["cat", "/root/.ssh/id_rsa"], secret=True)
    if not pubkey or "PRIVATE KEY" not in privkey:
        raise RuntimeError(f"{donor.name}: incomplete /root/.ssh/id_rsa keypair")

    host_entries = [
        f"{node.private_ip} {node.name}" for node in peers if node.private_ip and node.name
    ]
    host_entries.extend(str(entry).strip() for entry in extra_hosts_entries if str(entry).strip())
    hosts_ensure = " && ".join(
        f"grep -qxF '{entry}' /etc/hosts || echo '{entry}' >> /etc/hosts" for entry in host_entries
    )

    _distribute_shared_key(peers, pubkey, privkey, runner)
    run_parallel(
        peers,
        lambda node: _prepare_one(node, pubkey, hosts_ensure, peers, runner),
        label=lambda node: node.name,
        what="Mesh SSH hosts/known_hosts",
    )
    targets = _mesh_verify_targets(peers)
    run_parallel(
        targets,
        lambda item: _verify_one(item[0], item[1], item[2], runner),
        label=lambda item: f"{item[1]} -> {item[2]}",
        what="Mesh SSH verify",
        max_workers=_MESH_VERIFY_MAX_WORKERS,
    )
    logger.info("Full-mesh SSH ready among %s node(s)", len(peers))


def _ensure_key(host: str, name: str, runner: CommandRunner) -> None:
    runner.run(
        host,
        [
            "bash",
            "-lc",
            "mkdir -p /root/.ssh && chmod 700 /root/.ssh && "
            "test -f /root/.ssh/id_rsa || ssh-keygen -t rsa -N '' -f /root/.ssh/id_rsa && "
            "chmod 600 /root/.ssh/id_rsa /root/.ssh/id_rsa.pub",
        ],
    )
    logger.debug("Cluster SSH key present on %s", name)


def _distribute_shared_key(
    peers: list[NodeSpec],
    pubkey: str,
    privkey: str,
    runner: CommandRunner,
) -> None:
    """Copy the donor keypair onto every target node via the controller."""
    with tempfile.TemporaryDirectory(prefix="ceph-zypper-ssh-") as tmp:
        tmp_path = Path(tmp)
        priv_path = tmp_path / "id_rsa"
        pub_path = tmp_path / "id_rsa.pub"
        priv_path.write_text(
            privkey if privkey.endswith("\n") else privkey + "\n", encoding="utf-8"
        )
        pub_path.write_text(pubkey if pubkey.endswith("\n") else pubkey + "\n", encoding="utf-8")
        priv_path.chmod(0o600)

        def _one(node: NodeSpec) -> None:
            runner.run(
                node.private_ip,
                [
                    "bash",
                    "-lc",
                    "mkdir -p /root/.ssh && chmod 700 /root/.ssh",
                ],
            )
            runner.put(node.private_ip, str(priv_path), "/root/.ssh/id_rsa")
            runner.put(node.private_ip, str(pub_path), "/root/.ssh/id_rsa.pub")
            runner.run(
                node.private_ip,
                ["bash", "-lc", "chmod 600 /root/.ssh/id_rsa /root/.ssh/id_rsa.pub"],
            )

        run_parallel(
            peers,
            _one,
            label=lambda node: node.name,
            what="Distribute shared root SSH key",
        )


def _prepare_one(
    node: NodeSpec,
    pubkey: str,
    hosts_ensure: str,
    peers: list[NodeSpec],
    runner: CommandRunner,
) -> None:
    """Install pubkey/hosts/known_hosts on one peer; retry transient SSH banner resets."""
    retry(
        lambda: _prepare_node(node, pubkey, hosts_ensure, peers, runner),
        attempts=_MESH_PREPARE_ATTEMPTS,
        delay_seconds=_MESH_PREPARE_DELAY_SECONDS,
        what=f"Mesh SSH hosts/known_hosts {node.name}",
    )


def _prepare_node(
    node: NodeSpec,
    pubkey: str,
    hosts_ensure: str,
    peers: list[NodeSpec],
    runner: CommandRunner,
) -> None:
    _install_pubkey(node.private_ip, pubkey, runner)
    if hosts_ensure:
        runner.run(
            node.private_ip,
            ["bash", "-lc", f"touch /etc/hosts && {hosts_ensure}"],
        )
    _seed_known_hosts(node.private_ip, peers, runner)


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
    host: str,
    peers: list[NodeSpec],
    runner: CommandRunner,
) -> None:
    ip_list = " ".join(node.private_ip for node in peers)
    name_list = " ".join(node.name for node in peers if node.name)
    runner.run(
        host,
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
            "truncate -s 0 /root/.ssh/known_hosts && "
            f"ssh-keyscan -T 5 -H {ip_list} {name_list} >> /root/.ssh/known_hosts 2>/dev/null || true",
        ],
    )


def _mesh_verify_targets(peers: list[NodeSpec]) -> list[tuple[str, str, str]]:
    """(source_ip, source_name, target_hostname) for every ordered pair including self."""
    targets: list[tuple[str, str, str]] = []
    for src in peers:
        for dst in peers:
            if not dst.name:
                continue
            targets.append((src.private_ip, src.name, dst.name))
    return targets


def _verify_one(
    source_ip: str,
    source_name: str,
    target: str,
    runner: CommandRunner,
) -> None:
    logger.info("Verifying SSH %s -> %s", source_name, target)
    argv = [
        "ssh",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=15",
        "-o",
        "StrictHostKeyChecking=accept-new",
        f"root@{target}",
        "true",
    ]
    retry(
        lambda: runner.run(source_ip, argv),
        attempts=_MESH_VERIFY_ATTEMPTS,
        delay_seconds=_MESH_VERIFY_DELAY_SECONDS,
        what=f"Mesh SSH {source_name} -> {target}",
    )
