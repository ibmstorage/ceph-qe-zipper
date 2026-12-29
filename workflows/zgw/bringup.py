"""Run ZGW source-build + daemon bring-up on a protocol node with role ``zgw``."""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from typing import Any

import yaml

from framework.context.run_manifest import env_work_root, load_run_manifest
from helpers.ssh import CommandRunner
from library.zgw.config import ZgwBringupSpec, load_zgw_profile
from library.zgw.script import render_bringup_script
from library.zgw.testid_defaults import (
    TESTID_BUCKET,
    TESTID_UID,
    testid_access_key,
    testid_secret_key,
)

logger = logging.getLogger(__name__)


def pick_zgw_protocol_node(manifest: dict[str, Any]) -> dict[str, Any]:
    """First cluster node with role ``zgw`` (must also be protocol)."""
    nodes = manifest.get("nodes") or []
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("run manifest has no nodes; deploy first")
    for node in nodes:
        if not isinstance(node, dict):
            continue
        roles = node.get("roles") or ()
        role_names = {str(r) for r in roles}
        if "zgw" not in role_names:
            continue
        ip = str(node.get("private_ip") or "").strip()
        if ip:
            return node
    raise ValueError(
        "no node with role 'zgw' in run.yaml; add services.zgw and "
        "roles: [protocol, zgw] on a protocol node in the context"
    )


def resolve_gpfs_root(spec: ZgwBringupSpec, filesystem_mount: str) -> str:
    if spec.gpfs_root.strip():
        return spec.gpfs_root.strip()
    mount = (filesystem_mount or "").rstrip("/")
    if not mount:
        raise ValueError("filesystem_mount missing in run manifest")
    return f"{mount}/rgw-nsfs"


def bringup_zgw_on_protocol_node(
    *,
    env_name: str,
    work_dir: Path,
    runner: CommandRunner,
    configuration: str | Path | None = None,
    zgw_profile: str = "zgw-default",
    spec_overrides: ZgwBringupSpec | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """
    Upload and run the ZGW bring-up script on the first ``zgw`` protocol node.

    Opt-in via context ``services.zgw`` (not enabled by default).
    """
    manifest_path = env_work_root(work_dir, env_name) / "run.yaml"
    manifest = load_run_manifest(manifest_path)
    if not manifest:
        raise FileNotFoundError(f"run manifest missing: {manifest_path} (deploy first)")

    node = pick_zgw_protocol_node(manifest)
    host = str(node["private_ip"])
    mount = str(manifest.get("filesystem_mount") or "")

    spec = spec_overrides or load_zgw_profile(configuration, profile=zgw_profile)
    gpfs_root = resolve_gpfs_root(spec, mount)
    script = render_bringup_script(spec, gpfs_root=gpfs_root)

    logger.info(
        "ZGW bring-up on protocol node %s (%s) gpfs_root=%s port=%s dry_run=%s",
        node.get("name"),
        host,
        gpfs_root,
        spec.port,
        dry_run,
    )
    if dry_run:
        logger.info("Dry-run: skip SSH; script length=%s bytes", len(script))
        info = _zgw_info(node=node, host=host, spec=spec, gpfs_root=gpfs_root)
        _write_zgw_manifest(manifest_path, info)
        return info

    remote = spec.remote_script
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", suffix="-zgw-bringup.sh", delete=False
    ) as handle:
        handle.write(script)
        local = handle.name
    try:
        runner.put(host, local, remote)
        runner.run(host, ["chmod", "755", remote], action="chmod ZGW bring-up script")
        runner.run(
            host,
            ["bash", remote],
            action=f"ZGW source-build + daemon bring-up on {host}",
        )
    finally:
        Path(local).unlink(missing_ok=True)

    info = _zgw_info(node=node, host=host, spec=spec, gpfs_root=gpfs_root)
    _write_zgw_manifest(manifest_path, info)
    logger.info(
        "ZGW bring-up finished host=%s port=%s log=/tmp/rgw-nsfs-%s.log",
        host,
        spec.port,
        spec.port,
    )
    return info


def _zgw_info(
    *,
    node: dict[str, Any],
    host: str,
    spec: ZgwBringupSpec,
    gpfs_root: str,
) -> dict[str, Any]:
    # testid keys: public vstart / nsfs-impersonate-fixture lab defaults.
    build_dir = f"{spec.src_dir.rstrip('/')}/build"
    return {
        "host": host,
        "node_name": str(node.get("name") or ""),
        "node_id": str(node.get("id") or ""),
        "placement": "protocol",
        "repo_url": spec.repo_url,
        "branch": spec.branch,
        "src_dir": spec.src_dir,
        "build_dir": build_dir,
        "conf": f"{build_dir}/ceph.conf",
        "gpfs_root": gpfs_root,
        "port": spec.port,
        "ssl_port": spec.ssl_port,
        "endpoint": f"http://{host}:{spec.port}/",
        "https_endpoint": f"https://{host}:{spec.ssl_port}/",
        "ssl_cert": f"{build_dir}/zgw-lab.crt",
        "ssl_key": f"{build_dir}/zgw-lab.key",
        "account_name": TESTID_UID,
        "bucket_name": TESTID_BUCKET,
        "access_key": testid_access_key(),
        "secret_key": testid_secret_key(),
    }


def _write_zgw_manifest(path: Path, info: dict[str, Any]) -> None:
    data = load_run_manifest(path)
    if not data:
        return
    data["zgw"] = dict(info)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
