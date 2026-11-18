"""Load per-RHEL-major release catalogs from configs/os/."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from library.os.subscription import default_repos_for_major

ROOT = Path(__file__).resolve().parents[2]
OS_RELEASES_DIR = ROOT / "configs" / "os"


def release_id_for_os(os_cfg: dict[str, Any]) -> str:
    """Return catalog id such as rhel-9 from release: or family+major."""
    explicit = str(os_cfg.get("release") or "").strip()
    if explicit:
        return explicit
    family = str(os_cfg.get("family") or "rhel").strip().lower() or "rhel"
    major = os_cfg.get("major")
    if major is None:
        raise ValueError("os profile needs release: or major to resolve an OS catalog")
    return f"{family}-{int(major)}"


def load_os_release(
    release_id: str,
    *,
    releases_dir: Path | None = None,
) -> dict[str, Any]:
    """Load configs/os/<release_id>.yaml (for example rhel-9.yaml)."""
    directory = releases_dir or OS_RELEASES_DIR
    path = directory / f"{release_id}.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"OS release catalog not found: {path}")
    with path.open(encoding="utf-8") as handle:
        loaded = yaml.safe_load(handle)
    if not isinstance(loaded, dict):
        raise ValueError(f"{path}: must be a mapping")
    return loaded


def subscription_repos_for_os(
    os_cfg: dict[str, Any],
    *,
    releases_dir: Path | None = None,
) -> tuple[str, ...]:
    """
    RHSM repo ids for this OS profile.

    Prefer subscription.repos in configs/os/<release>.yaml.
    Fall back to default_repos_for_major when the catalog is missing or has no repos.
    """
    try:
        release = load_os_release(release_id_for_os(os_cfg), releases_dir=releases_dir)
    except (FileNotFoundError, ValueError, TypeError):
        return default_repos_for_major(_require_major(os_cfg.get("major")))
    block = release.get("subscription")
    if not isinstance(block, dict):
        return default_repos_for_major(_require_major(release.get("major", os_cfg.get("major"))))
    repos_raw = block.get("repos")
    if not isinstance(repos_raw, list) or not repos_raw:
        return default_repos_for_major(_require_major(release.get("major", os_cfg.get("major"))))
    repos = tuple(str(item) for item in repos_raw if str(item).strip())
    if not repos:
        return default_repos_for_major(_require_major(release.get("major", os_cfg.get("major"))))
    return repos


def _require_major(value: Any) -> int:
    """Coerce a catalog/profile major to int; raise when missing."""
    if value is None:
        raise ValueError("os major is required to resolve default RHSM repos")
    return int(value)
