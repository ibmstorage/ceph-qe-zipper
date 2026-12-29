"""Session fixtures for live suites. Skip unless run via ceph-zypper run-tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from framework.context.loader import ROOT, load_env_context
from framework.context.run_manifest import env_work_root, load_run_manifest
from helpers.ssh import CommandRunner, ParamikoRunner

_RUNTIME: dict[str, Any] | None = None


def set_runtime_context(context: dict[str, Any] | None) -> None:
    global _RUNTIME
    _RUNTIME = context


def get_runtime_context() -> dict[str, Any] | None:
    return _RUNTIME


@pytest.fixture(scope="session")
def env_context() -> dict[str, Any]:
    ctx = get_runtime_context()
    if ctx is None:
        pytest.skip("No runtime context (run via ceph-zypper run-tests)")
    return ctx


@pytest.fixture(scope="session")
def run_manifest(env_context: dict[str, Any]) -> dict[str, Any]:
    """Load work/context/<env>/run.yaml written by deploy."""
    cached = env_context.get("run_manifest")
    if isinstance(cached, dict) and cached:
        return cached
    path_raw = env_context.get("run_manifest_path") or ""
    path = Path(str(path_raw)) if path_raw else Path()
    if not path.is_file():
        work = Path(str(env_context.get("work_dir") or (ROOT / "work")))
        env_name = str(env_context.get("env_name") or "")
        path = env_work_root(work, env_name) / "run.yaml"
    if not path.is_file():
        pytest.skip(f"run manifest missing: {path} (deploy the env first)")
    loaded = load_run_manifest(path)
    if not loaded:
        pytest.skip(f"run manifest empty: {path}")
    return loaded


@pytest.fixture(scope="session")
def configured_protocols(run_manifest: dict[str, Any]) -> tuple[str, ...]:
    raw = run_manifest.get("protocols") or ()
    return tuple(str(item) for item in raw if str(item).strip())


@pytest.fixture(scope="session")
def ces_addresses(run_manifest: dict[str, Any]) -> tuple[str, ...]:
    raw = run_manifest.get("ces_addresses") or ()
    addresses = tuple(str(item) for item in raw if str(item).strip())
    if not addresses:
        pytest.skip("run manifest has no ces_addresses")
    return addresses


@pytest.fixture(scope="session")
def filesystem_mount(run_manifest: dict[str, Any]) -> str:
    mount = str(run_manifest.get("filesystem_mount") or "").strip()
    if not mount.startswith("/"):
        pytest.skip("run manifest missing filesystem_mount")
    return mount


@pytest.fixture(scope="session")
def client_private_ip(run_manifest: dict[str, Any]) -> str:
    """First CES protocol client (access=protocol); not the Scale/GPFS client."""
    clients = run_manifest.get("clients") or []
    if not isinstance(clients, list) or not clients:
        pytest.skip("run manifest has no protocol client VSIs")
    first = clients[0]
    if not isinstance(first, dict):
        pytest.skip("invalid clients entry in run manifest")
    ip = str(first.get("private_ip") or "").strip()
    if not ip:
        pytest.skip("client private_ip is empty")
    return ip


@pytest.fixture(scope="session")
def gpfs_client_private_ip(run_manifest: dict[str, Any]) -> str:
    """First Scale client VSI (access=gpfs) for native POSIX IO."""
    clients = run_manifest.get("scale_clients") or []
    if not isinstance(clients, list) or not clients:
        pytest.skip("run manifest has no scale_clients (access=gpfs)")
    first = clients[0]
    if not isinstance(first, dict):
        pytest.skip("invalid scale_clients entry in run manifest")
    ip = str(first.get("private_ip") or "").strip()
    if not ip:
        pytest.skip("scale client private_ip is empty")
    return ip


@pytest.fixture(scope="session")
def admin_private_ip(env_context: dict[str, Any], run_manifest: dict[str, Any]) -> str:
    """Prefer the admin node from the deployment context; else first Scale node."""
    nodes = run_manifest.get("nodes") or []
    if not isinstance(nodes, list) or not nodes:
        pytest.skip("run manifest has no Scale nodes")
    context_path = str(env_context.get("context") or "").strip()
    if context_path:
        try:
            env = load_env_context(
                context_path,
                env_name=str(env_context.get("env_name") or "live"),
                configuration=env_context.get("configuration") or None,
                credentials=env_context.get("credentials") or None,
            )
            cluster_id = str(run_manifest.get("cluster_id") or "")
            spec = env.clusters.get(cluster_id) or next(iter(env.clusters.values()))
            admin_id = spec.admin_node().id
            for node in nodes:
                if isinstance(node, dict) and str(node.get("id") or "") == admin_id:
                    ip = str(node.get("private_ip") or "").strip()
                    if ip:
                        return ip
        except Exception as exc:  # noqa: BLE001 — live fixture: fall back to first node
            # Context load can fail if credentials/profiles differ; still allow IO tests.
            import logging

            logging.getLogger(__name__).warning(
                "Could not resolve admin from context (%s); using first Scale node",
                exc,
            )
    first = nodes[0]
    if not isinstance(first, dict):
        pytest.skip("invalid nodes entry in run manifest")
    ip = str(first.get("private_ip") or "").strip()
    if not ip:
        pytest.skip("Scale node private_ip is empty")
    return ip


@pytest.fixture(scope="session")
def ssh_runner(env_context: dict[str, Any]) -> CommandRunner:
    """SSH into cluster/client VSIs using credentials ssh_private_key."""
    key = _ssh_private_key_from_runtime(env_context)
    if not key:
        pytest.skip(
            "ssh_private_key missing; set credentials.yaml or pass a key that "
            "matches the IBM Cloud VSI key"
        )
    path = Path(key).expanduser()
    if not path.is_file():
        pytest.skip(f"SSH private key not found: {path}")
    return ParamikoRunner(str(path))


def _ssh_private_key_from_runtime(env_context: dict[str, Any]) -> str:
    creds_path = str(env_context.get("credentials") or "").strip()
    if not creds_path:
        default = ROOT / "configs" / "credentials.yaml"
        creds_path = str(default) if default.is_file() else ""
    if not creds_path:
        return str(Path("~/.ssh/id_rsa").expanduser())
    path = Path(creds_path).expanduser()
    if not path.is_file():
        return ""
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        return ""
    value = loaded.get("ssh_private_key")
    if value:
        return str(value)
    return str(Path("~/.ssh/id_rsa").expanduser())


@pytest.fixture(scope="session")
def zipper_info(run_manifest: dict[str, Any]) -> dict[str, Any]:
    """ZGW / Zipper metadata from run.yaml (``zgw``; legacy ``zipper`` accepted)."""
    block = run_manifest.get("zgw")
    if not isinstance(block, dict):
        block = run_manifest.get("zipper")
    if not isinstance(block, dict) or not block.get("endpoint"):
        pytest.skip(
            "run manifest has no zgw endpoint (add services.zgw at deploy or bring up in test)"
        )
    return block
