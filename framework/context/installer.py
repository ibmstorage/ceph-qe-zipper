"""Resolve a Scale installer from the profile, credentials, and CLI overrides."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from framework.context.errors import ContextError

EDITIONS = ("developer", "data-access", "data-management", "erasure-code")
BUILDS = ("release", "dev")
INSTALLER_SOURCES = ("nfs", "http", "local")


@dataclass
class InstallerSpec:
    """Resolved installer. A dev build must name a location; a release must name a file."""

    edition: str
    build: str
    version: str
    source: str
    location: str
    filename: str


def resolve_installer(
    profile: dict[str, Any],
    profile_name: str,
    secrets: dict[str, Any],
    *,
    export_override: str = "",
    filename_override: str = "",
    source_override: str = "",
) -> InstallerSpec:
    """Later sources win: profile, then credentials scale_installer, then CLI flags."""
    edition = str(profile.get("edition") or "developer")
    build = str(profile.get("build") or "release")
    source = source_override or str(profile["installer_source"])
    if edition not in EDITIONS:
        raise ContextError(f"{profile_name}: edition must be one of {', '.join(EDITIONS)}")
    if build not in BUILDS:
        raise ContextError(f"{profile_name}: build must be one of {', '.join(BUILDS)}")
    if source not in INSTALLER_SOURCES:
        raise ContextError(f"{profile_name}: installer_source must be one of {INSTALLER_SOURCES}")

    creds = secrets.get("scale_installer")
    creds_map = creds if isinstance(creds, dict) else {}
    location = str(profile.get("installer_export") or "")
    filename = str(profile.get("installer_filename") or "")
    location = _credential_location(source, creds_map) or location
    explicit_filename = ""
    if creds_map.get("filename"):
        explicit_filename = str(creds_map["filename"])
        filename = explicit_filename
    if export_override:
        location = export_override
    if filename_override:
        explicit_filename = filename_override
        filename = filename_override
    if not source_override and _exists_locally(location):
        source = "local"
    if source == "local":
        source, location, filename = _resolve_local(profile_name, location, explicit_filename)

    if build == "release" and not filename:
        raise ContextError(f"{profile_name}: a release build requires installer_filename")
    if build == "dev" and not location:
        raise ContextError(
            f"{profile_name}: a dev build requires an installer location "
            "(profile installer_export, credentials scale_installer, or --installer-export)"
        )
    return InstallerSpec(
        edition=edition,
        build=build,
        version=str(profile["version"]),
        source=source,
        location=location,
        filename=filename,
    )


def local_installer_file(package: InstallerSpec) -> Path:
    """Return the installer file on the machine that runs ceph-zypper."""
    if package.source != "local":
        raise ContextError(f"installer source {package.source} is not local")
    path = Path(package.location).expanduser()
    if path.is_file():
        return path
    candidate = path / package.filename
    if candidate.is_file():
        return candidate
    raise FileNotFoundError(f"installer file not found: {candidate}")


def _exists_locally(location: str) -> bool:
    if not location or "://" in location:
        return False
    if ":" in location and not location.startswith(("/", "~", ".")):
        return False
    return Path(location).expanduser().exists()


def _resolve_local(
    profile_name: str,
    location: str,
    explicit_filename: str,
) -> tuple[str, str, str]:
    if not location:
        raise ContextError(
            f"{profile_name}: a local installer requires --installer-export "
            "or credentials scale_installer.local_path"
        )
    path = Path(location).expanduser()
    if path.is_file():
        if explicit_filename and explicit_filename != path.name:
            raise ContextError(
                f"{profile_name}: installer filename {explicit_filename} "
                f"does not match {path.name}"
            )
        return "local", str(path), path.name
    if not path.is_dir():
        raise ContextError(f"{profile_name}: local installer path not found: {path}")
    if explicit_filename:
        if not (path / explicit_filename).is_file():
            raise ContextError(f"{profile_name}: {explicit_filename} not found in {path}")
        return "local", str(path), explicit_filename
    matches = sorted(path.glob("Storage_Scale_*-Linux-install"))
    files = [item for item in matches if item.is_file()]
    if len(files) == 1:
        return "local", str(path), files[0].name
    if not files:
        raise ContextError(f"{profile_name}: no Storage_Scale_*-Linux-install file in {path}")
    names = ", ".join(item.name for item in files)
    raise ContextError(
        f"{profile_name}: multiple installers in {path} ({names}); set --installer-filename"
    )


def _credential_location(source: str, creds: dict[str, Any]) -> str:
    key = {"nfs": "nfs_server", "http": "http_url", "local": "local_path"}.get(source, "")
    if not key:
        return ""
    value = creds.get(key)
    return str(value) if value else ""
