"""Resolve absolute paths to Scale toolkit binaries on the admin node.

Each SSH session is non-interactive and does not keep PATH exports from a prior
command. Callers must use these absolute paths as argv[0] instead of relying on PATH.
"""

from __future__ import annotations

import logging

from helpers.ssh import CommandRunner

logger = logging.getLogger(__name__)

# Newest install wins when multiple version dirs exist under /usr/lpp/mmfs.
_SPECTRUMSCALE_FIND = (
    "ls -1 /usr/lpp/mmfs/*/ansible-toolkit/spectrumscale 2>/dev/null | sort -V | tail -1"
)
_MM_BIN = "/usr/lpp/mmfs/bin"


def resolve_spectrumscale(runner: CommandRunner, host: str) -> str:
    """Return the absolute path to spectrumscale on host after silent install."""
    out = runner.run(host, ["bash", "-lc", _SPECTRUMSCALE_FIND]).strip()
    path = out.splitlines()[-1].strip() if out else ""
    if not path.endswith("/spectrumscale"):
        raise RuntimeError(
            f"{host}: spectrumscale not found under /usr/lpp/mmfs/*/ansible-toolkit; "
            "confirm the silent installer completed (Install_IBM_Scale.md step 4)"
        )
    runner.run(host, ["test", "-x", path])
    logger.info("Using spectrumscale at %s on %s", path, host)
    return path


def resolve_mm_binary(runner: CommandRunner, host: str, name: str) -> str:
    """Return an absolute ``/usr/lpp/mmfs/bin/<name>`` path that exists on host.

    Scale 6.x ships ``mmlscluster``; older docs say ``mmgetcluster``, which is often
    missing. Call this after Scale packages are installed — before that, the bin
    directory is empty and a bare-name fallback would fail later with exit 127.
    """
    if not name or "/" in name:
        raise ValueError(f"invalid mm binary name: {name!r}")
    candidates = [name]
    if name == "mmgetcluster":
        candidates = ["mmlscluster", "mmgetcluster"]
    elif name == "mmlscluster":
        candidates = ["mmlscluster", "mmgetcluster"]
    tried: list[str] = []
    for candidate in candidates:
        path = f"{_MM_BIN}/{candidate}"
        tried.append(path)
        try:
            runner.run(host, ["test", "-x", path])
            if candidate != name:
                logger.info("%s: %s missing; using %s", host, f"{_MM_BIN}/{name}", path)
            return path
        except RuntimeError:
            continue
    raise RuntimeError(
        f"{host}: none of {tried} are executable; "
        "confirm Scale packages are installed before mm* queries"
    )
