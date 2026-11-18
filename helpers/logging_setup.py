"""Configure root logging for the ceph-zypper CLI."""

from __future__ import annotations

import logging
from pathlib import Path

# Match ceph-qe-interop style: timestamp | LEVEL | logger | message
_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)-30s | %(message)s"
_DATEFMT = "%Y-%m-%d %H:%M:%S"


def configure_logging(*, verbose: bool = False, log_file: str = "") -> None:
    """Set console (and optional file) logging. Safe to call once at CLI start."""
    level = logging.DEBUG if verbose else logging.INFO
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(level)

    formatter = logging.Formatter(_FORMAT, datefmt=_DATEFMT)

    console = logging.StreamHandler()
    console.setLevel(level)
    console.setFormatter(formatter)
    root.addHandler(console)

    if log_file:
        path = Path(log_file).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(path, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
        logging.getLogger(__name__).info("Logging to %s", path)

    # Paramiko logs every connect/auth/sftp at INFO; keep our own SSH$ lines instead.
    # Applied even when root is DEBUG (-v) so Jenkins stays readable.
    for name in ("paramiko", "paramiko.transport", "paramiko.transport.sftp"):
        logging.getLogger(name).setLevel(logging.WARNING)
