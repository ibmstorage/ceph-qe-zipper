"""Zipper (RGW NSFS) bring-up defaults and profile load."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class ZipperBringupSpec:
    """Lab defaults matching the manual NSFS bring-up script (source build, no RPM)."""

    enabled: bool = True
    repo_url: str = "https://github.com/ceph/ceph.git"
    branch: str = "rgw-standalone"
    src_dir: str = "/root/ceph-nsfs"
    port: int = 8000
    ninja_jobs: int = 1
    gpfs_root: str = ""
    adopt_cfg: str = ""
    rgw_user: str = "rgwnsfs"
    rgw_uid: int = 71000
    remote_script: str = "/root/ceph-zypper-zipper-bringup.sh"


def load_zipper_profile(
    configuration: str | Path | None,
    *,
    profile: str = "default",
) -> ZipperBringupSpec:
    """Load ``zipper.<profile>`` from configuration.yaml; missing keys keep defaults."""
    base = ZipperBringupSpec()
    if not configuration:
        return base
    path = Path(configuration)
    if not path.is_file():
        return base
    loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    block = loaded.get("zipper") if isinstance(loaded, dict) else None
    if not isinstance(block, dict):
        return base
    raw = block.get(profile) or block.get("default") or {}
    if not isinstance(raw, dict):
        return base
    return _merge(base, raw)


def _merge(base: ZipperBringupSpec, raw: dict[str, Any]) -> ZipperBringupSpec:
    enabled = base.enabled
    if "enabled" in raw:
        enabled = bool(raw.get("enabled"))
    return ZipperBringupSpec(
        enabled=enabled,
        repo_url=str(raw.get("repo_url") or base.repo_url),
        branch=str(raw.get("branch") or base.branch),
        src_dir=str(raw.get("src_dir") or base.src_dir),
        port=int(raw.get("port") or base.port),
        ninja_jobs=int(raw.get("ninja_jobs") or base.ninja_jobs),
        gpfs_root=str(raw.get("gpfs_root") or base.gpfs_root),
        adopt_cfg=str(raw.get("adopt_cfg") or base.adopt_cfg),
        rgw_user=str(raw.get("rgw_user") or base.rgw_user),
        rgw_uid=int(raw.get("rgw_uid") or base.rgw_uid),
        remote_script=str(raw.get("remote_script") or base.remote_script),
    )
