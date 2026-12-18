"""ZGW (RGW NSFS) bring-up defaults and profile load."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class ZgwBringupSpec:
    """Code defaults for lab NSFS bring-up (source build, no RPM).

    ``ninja_jobs=0`` means auto ``max(1, nproc/2)`` on the target node.
    Presence of context ``services.zgw`` opts into install — not an ``enabled`` flag.
    """

    repo_url: str = "https://github.com/ceph/ceph.git"
    branch: str = "rgw-standalone"
    src_dir: str = "/root/ceph-nsfs"
    port: int = 8000
    ssl_port: int = 8443
    ninja_jobs: int = 0
    gpfs_root: str = ""
    adopt_cfg: str = ""
    rgw_user: str = "rgwnsfs"
    rgw_uid: int = 71000
    remote_script: str = "/root/ceph-zypper-zgw-bringup.sh"


def load_zgw_profile(
    configuration: str | Path | None,
    *,
    profile: str = "zgw-default",
) -> ZgwBringupSpec:
    """Load ``zgw.<profile>`` from configuration.yaml; missing keys keep code defaults.

    Accepts legacy key ``zipper`` for one release if ``zgw`` is absent.
    """
    base = ZgwBringupSpec()
    if not configuration:
        return base
    path = Path(configuration)
    if not path.is_file():
        return base
    loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(loaded, dict):
        return base
    block = loaded.get("zgw")
    if not isinstance(block, dict):
        block = loaded.get("zipper")
    if not isinstance(block, dict):
        return base
    # Prefer exact profile, then zgw-default, then default (legacy).
    raw = block.get(profile) or block.get("zgw-default") or block.get("default") or {}
    if not isinstance(raw, dict):
        return base
    return _merge(base, raw)


def _merge(base: ZgwBringupSpec, raw: dict[str, Any]) -> ZgwBringupSpec:
    ninja = base.ninja_jobs
    if "ninja_jobs" in raw and raw.get("ninja_jobs") is not None:
        ninja = int(raw["ninja_jobs"])
    return ZgwBringupSpec(
        repo_url=str(raw.get("repo_url") or base.repo_url),
        branch=str(raw.get("branch") or base.branch),
        src_dir=str(raw.get("src_dir") or base.src_dir),
        port=int(raw.get("port") or base.port),
        ssl_port=int(raw.get("ssl_port") or base.ssl_port),
        ninja_jobs=ninja,
        gpfs_root=str(raw.get("gpfs_root") or base.gpfs_root),
        adopt_cfg=str(raw.get("adopt_cfg") or base.adopt_cfg),
        rgw_user=str(raw.get("rgw_user") or base.rgw_user),
        rgw_uid=int(raw.get("rgw_uid") or base.rgw_uid),
        remote_script=str(raw.get("remote_script") or base.remote_script),
    )
