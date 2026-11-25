"""Configure root logging for the ceph-zypper CLI."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

# Match ceph-qe-interop style: timestamp | LEVEL | logger | message
_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)-30s | %(message)s"
_DATEFMT = "%Y-%m-%d %H:%M:%S"


class _CurrentStderrHandler(logging.StreamHandler):
    """Write to the *current* ``sys.stderr`` on each emit.

    A normal ``StreamHandler()`` freezes the pre-pytest stderr fd, so INFO
    bypasses pytest capture and leaks onto the console even without ``-s``.
    Rebinding each emit lets capture hide console logs unless ``-s`` is set.
    """

    def __init__(self) -> None:
        super().__init__(stream=sys.stderr)

    def emit(self, record: logging.LogRecord) -> None:
        self.stream = sys.stderr
        super().emit(record)


def configure_logging(*, verbose: bool = False, log_file: str = "", ssh_log: str = "") -> None:
    """
    Set console (and optional file) logging. Safe to call once at CLI start.

    Console stays INFO unless ``-v`` (DEBUG). When ``--log-file`` is set, the
    file always captures DEBUG. Optional ``ssh_log`` selects ``summary``
    (labeled blocks, default) or ``full`` (live stream). Console uses the
    current ``sys.stderr`` so pytest capture hides INFO unless ``-s``.
    """
    if ssh_log:
        from helpers.ssh import set_ssh_log_mode

        set_ssh_log_mode(ssh_log)

    console_level = logging.DEBUG if verbose else logging.INFO
    root = logging.getLogger()
    root.handlers.clear()
    # Root stays DEBUG so a file handler can record SSH detail while console is INFO.
    root.setLevel(logging.DEBUG)

    formatter = logging.Formatter(_FORMAT, datefmt=_DATEFMT)

    console = _CurrentStderrHandler()
    console.setLevel(console_level)
    console.setFormatter(formatter)
    root.addHandler(console)

    if log_file:
        path = Path(log_file).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(path, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
        logging.getLogger(__name__).info("Logging to %s", path)

    # Paramiko logs every connect/auth/sftp at INFO; keep our own Running command lines instead.
    # Applied even when root is DEBUG (-v) so Jenkins stays readable.
    for name in ("paramiko", "paramiko.transport", "paramiko.transport.sftp"):
        logging.getLogger(name).setLevel(logging.WARNING)
