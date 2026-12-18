"""Thin run manifest written after provision. Teardown prefers cloud tags."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from framework.context.errors import ContextError
from library.ibmcloud.types import ProvisionedCluster


def env_work_root(work_dir: Path, env_name: str) -> Path:
    return work_dir / "context" / env_name


def write_run_manifest(
    path: Path,
    *,
    env_name: str,
    context_path: str,
    provisioned: ProvisionedCluster,
    protocols: tuple[str, ...],
    filesystem_mount: str,
    s3: dict[str, Any] | None = None,
    node_roles: dict[str, tuple[str, ...]] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    roles_by_id = node_roles or {}
    payload: dict[str, Any] = {
        "env_name": env_name,
        "context_path": context_path,
        "cluster_id": provisioned.cluster_id,
        "ces_addresses": list(provisioned.ces_addresses),
        "ces_reserved_ip_ids": list(provisioned.ces_reserved_ip_ids),
        "protocols": list(protocols),
        "filesystem_mount": filesystem_mount,
        "nodes": [
            {
                "id": node.node_id,
                "name": node.name,
                "instance_id": node.instance_id,
                "private_ip": node.private_ip,
                "reserved_ip_id": node.reserved_ip_id,
                "role": node.role,
                "roles": list(roles_by_id.get(node.node_id) or ()),
                "devices": list(node.devices),
            }
            for node in provisioned.nodes
        ],
        "clients": [
            {
                "id": node.node_id,
                "name": node.name,
                "instance_id": node.instance_id,
                "private_ip": node.private_ip,
                "reserved_ip_id": node.reserved_ip_id,
                "access": "protocol",
            }
            for node in provisioned.clients
            if node.role != "gpfs-client"
        ],
        "scale_clients": [
            {
                "id": node.node_id,
                "name": node.name,
                "instance_id": node.instance_id,
                "private_ip": node.private_ip,
                "reserved_ip_id": node.reserved_ip_id,
                "access": "gpfs",
            }
            for node in provisioned.clients
            if node.role == "gpfs-client"
        ],
        "cloud": {
            "vpc_id": provisioned.cloud.vpc_id,
            "subnet_id": provisioned.cloud.subnet_id,
            "zone": provisioned.cloud.zone,
            "image_id": provisioned.cloud.image_id,
        },
    }
    if s3:
        payload["s3"] = dict(s3)
    try:
        path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    except OSError as exc:
        raise ContextError(f"failed to write run manifest {path}: {exc}") from exc


def load_run_manifest(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    return loaded if isinstance(loaded, dict) else {}
