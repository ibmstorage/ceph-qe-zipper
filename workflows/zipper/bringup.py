"""Run zipper source-build + daemon bring-up on a GPFS client node."""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from typing import Any

import yaml

from framework.context.run_manifest import env_work_root, load_run_manifest
from helpers.ssh import CommandRunner
from library.zipper.config import ZipperBringupSpec, load_zipper_profile
from library.zipper.script import render_bringup_script

logger = logging.getLogger(__name__)


def pick_gpfs_client(manifest: dict[str, Any]) -> dict[str, Any]:
    """
    First Scale **GPFS client** VSI (``scale_clients`` / ``access: gpfs``).

    Zipper runs here (not on CES protocol nodes) so NSFS uses the local GPFS mount.
    """
    clients = manifest.get("scale_clients") or []
    if not isinstance(clients, list) or not clients:
        raise ValueError(
            "run manifest has no scale_clients; deploy a context with "
            "access=gpfs client(s) for zipper placement"
        )
    for client in clients:
        if not isinstance(client, dict):
            continue
        ip = str(client.get("private_ip") or "").strip()
        if ip:
            return client
    raise ValueError("scale_clients entries have empty private_ip")


def resolve_gpfs_root(spec: ZipperBringupSpec, filesystem_mount: str) -> str:
    if spec.gpfs_root.strip():
        return spec.gpfs_root.strip()
    mount = (filesystem_mount or "").rstrip("/")
    if not mount:
        raise ValueError("filesystem_mount missing in run manifest")
    return f"{mount}/rgw-nsfs"


def bringup_zipper_on_gpfs_client(
    *,
    env_name: str,
    work_dir: Path,
    runner: CommandRunner,
    configuration: str | Path | None = None,
    zipper_profile: str = "default",
    spec_overrides: ZipperBringupSpec | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """
    Upload and run the zipper bring-up script on the first GPFS client node.

    Shared for IBM Cloud and OCP Virt via ``run.yaml`` ``scale_clients``.
    """
    manifest_path = env_work_root(work_dir, env_name) / "run.yaml"
    manifest = load_run_manifest(manifest_path)
    if not manifest:
        raise FileNotFoundError(f"run manifest missing: {manifest_path} (deploy first)")

    node = pick_gpfs_client(manifest)
    host = str(node["private_ip"])
    mount = str(manifest.get("filesystem_mount") or "")

    spec = spec_overrides or load_zipper_profile(configuration, profile=zipper_profile)
    gpfs_root = resolve_gpfs_root(spec, mount)
    script = render_bringup_script(spec, gpfs_root=gpfs_root)

    logger.info(
        "Zipper bring-up on GPFS client %s (%s) gpfs_root=%s port=%s dry_run=%s",
        node.get("name"),
        host,
        gpfs_root,
        spec.port,
        dry_run,
    )
    if dry_run:
        logger.info("Dry-run: skip SSH; script length=%s bytes", len(script))
        info = _zipper_info(node=node, host=host, spec=spec, gpfs_root=gpfs_root)
        _write_zipper_manifest(manifest_path, info)
        return info

    remote = spec.remote_script
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", suffix="-zipper-bringup.sh", delete=False
    ) as handle:
        handle.write(script)
        local = handle.name
    try:
        runner.put(host, local, remote)
        runner.run(host, ["chmod", "755", remote], action="chmod zipper bring-up script")
        runner.run(
            host,
            ["bash", remote],
            action=f"zipper source-build + daemon bring-up on {host}",
        )
    finally:
        Path(local).unlink(missing_ok=True)

    info = _zipper_info(node=node, host=host, spec=spec, gpfs_root=gpfs_root)
    _write_zipper_manifest(manifest_path, info)
    logger.info(
        "Zipper bring-up finished host=%s port=%s log=/tmp/rgw-nsfs-%s.log",
        host,
        spec.port,
        spec.port,
    )
    return info


# Back-compat alias (placement is GPFS client, not CES protocol).
bringup_zipper_on_protocol_node = bringup_zipper_on_gpfs_client
pick_protocol_node = pick_gpfs_client


def _zipper_info(
    *,
    node: dict[str, Any],
    host: str,
    spec: ZipperBringupSpec,
    gpfs_root: str,
) -> dict[str, Any]:
    return {
        "host": host,
        "node_name": str(node.get("name") or ""),
        "placement": "gpfs-client",
        "repo_url": spec.repo_url,
        "branch": spec.branch,
        "src_dir": spec.src_dir,
        "gpfs_root": gpfs_root,
        "port": spec.port,
        "endpoint": f"http://{host}:{spec.port}/",
    }


def _write_zipper_manifest(path: Path, info: dict[str, Any]) -> None:
    data = load_run_manifest(path)
    if not data:
        return
    data["zipper"] = dict(info)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
