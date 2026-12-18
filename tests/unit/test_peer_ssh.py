"""Mesh SSH verify retries under parallel stampede."""

from __future__ import annotations

from pathlib import Path

import pytest

from framework.context.loader import ROOT, load_env_context
from framework.context.models import NodeSpec
from helpers.ssh import RecordingRunner
from tests.unit.support import write_test_credentials
from workflows.scale import peer_ssh
from workflows.scale.peer_ssh import _prepare_one, _verify_one, ensure_mesh_ssh

HA = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces.yaml"


class _FlakyMeshRunner(RecordingRunner):
    """Fail the first N BatchMode mesh verifies, then succeed."""

    def __init__(self, fail_count: int) -> None:
        super().__init__()
        self._remaining_failures = fail_count

    def run(self, host: str, argv: list[str], *, secret: bool = False, action: str = "") -> str:
        if argv[:1] == ["ssh"] and "BatchMode=yes" in argv and self._remaining_failures > 0:
            self._remaining_failures -= 1
            with self._lock:
                self.calls.append((host, list(argv)))
            raise RuntimeError(
                "SSH failed (255): kex_exchange_identification: Connection reset by peer"
            )
        return super().run(host, argv, secret=secret, action=action)


def test_verify_one_retries_connection_reset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(peer_ssh, "_MESH_VERIFY_ATTEMPTS", 3)
    monkeypatch.setattr(peer_ssh, "_MESH_VERIFY_DELAY_SECONDS", 0.0)
    runner = _FlakyMeshRunner(fail_count=2)
    _verify_one("10.0.0.1", "p2", "gpfs-client-1-0", runner)
    verify_calls = [
        argv for _host, argv in runner.calls if argv[:1] == ["ssh"] and "BatchMode=yes" in argv
    ]
    assert len(verify_calls) == 3


class _FlakyPrepareRunner(RecordingRunner):
    """Fail the first N /etc/hosts updates (paramiko banner reset), then succeed."""

    def __init__(self, fail_count: int) -> None:
        super().__init__()
        self._remaining_failures = fail_count

    def run(self, host: str, argv: list[str], *, secret: bool = False, action: str = "") -> str:
        joined = " ".join(argv)
        if "/etc/hosts" in joined and self._remaining_failures > 0:
            self._remaining_failures -= 1
            with self._lock:
                self.calls.append((host, list(argv)))
            raise RuntimeError(
                "Error reading SSH protocol banner[Errno 104] Connection reset by peer"
            )
        return super().run(host, argv, secret=secret, action=action)


def test_prepare_one_retries_banner_reset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(peer_ssh, "_MESH_PREPARE_ATTEMPTS", 3)
    monkeypatch.setattr(peer_ssh, "_MESH_PREPARE_DELAY_SECONDS", 0.0)
    node = NodeSpec(
        id="gpfs-client-1-0",
        roles=("gpfs_client",),
        failure_group=1,
        volumes=(),
        hostname="gpfs-client-1-0",
        private_ip="10.0.0.99",
    )
    peer = NodeSpec(
        id="n1",
        roles=("protocol",),
        failure_group=1,
        volumes=(),
        hostname="n1",
        private_ip="10.0.0.1",
    )
    runner = _FlakyPrepareRunner(fail_count=2)
    _prepare_one(
        node,
        "ssh-rsa AAAA test",
        "grep -qxF '10.0.0.1 n1' /etc/hosts || echo '10.0.0.1 n1' >> /etc/hosts",
        [peer, node],
        runner,
    )
    hosts_calls = [argv for _host, argv in runner.calls if "/etc/hosts" in " ".join(argv)]
    assert len(hosts_calls) == 3


def test_verify_one_exhausted_retries_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(peer_ssh, "_MESH_VERIFY_ATTEMPTS", 2)
    monkeypatch.setattr(peer_ssh, "_MESH_VERIFY_DELAY_SECONDS", 0.0)
    runner = _FlakyMeshRunner(fail_count=5)
    with pytest.raises(RuntimeError, match="Mesh SSH p2 -> gpfs-client-1-0 failed after 2"):
        _verify_one("10.0.0.1", "p2", "gpfs-client-1-0", runner)


def test_ensure_mesh_ssh_survives_transient_verify_reset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(peer_ssh, "_MESH_VERIFY_ATTEMPTS", 3)
    monkeypatch.setattr(peer_ssh, "_MESH_VERIFY_DELAY_SECONDS", 0.0)
    monkeypatch.setattr(peer_ssh, "_MESH_VERIFY_MAX_WORKERS", 4)
    env = load_env_context(
        HA,
        env_name="peer-retry",
        credentials=write_test_credentials(tmp_path),
        installer_export="nfs.lab.example:/export/scale",
    )
    spec = env.clusters["scale-1"]
    for index, node in enumerate(spec.nodes):
        node.private_ip = f"10.0.0.{50 + index}"
        node.hostname = f"retry-{node.id}"
    runner = _FlakyMeshRunner(fail_count=2)
    ensure_mesh_ssh(spec.nodes, runner, key_donor=spec.admin_node())
    verify_calls = [
        argv for _host, argv in runner.calls if argv[:1] == ["ssh"] and "BatchMode=yes" in argv
    ]
    # N^2 successful verifies + 2 transient failures retried.
    expected_ok = len(spec.nodes) * len(spec.nodes)
    assert len(verify_calls) == expected_ok + 2
