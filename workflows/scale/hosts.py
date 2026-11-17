"""Idempotent /etc/hosts helpers for Scale nodes and CES pool addresses."""

from __future__ import annotations

import logging
from collections.abc import Sequence

from helpers.parallel import run_parallel
from helpers.ssh import CommandRunner

logger = logging.getLogger(__name__)


def ces_host_lines(
    addresses: Sequence[str],
    *,
    name_prefix: str = "ces-ip",
) -> list[str]:
    """
    Build ``/etc/hosts`` lines for CES export IPs.

    ``mmces address add`` requires each CES IP to resolve (getent/hosts/DNS).
    Names are ``ces-ip-1``, ``ces-ip-2``, … — stable aliases for lab use.
    """
    lines: list[str] = []
    for index, raw in enumerate(addresses, start=1):
        ip = str(raw).strip()
        if not ip:
            continue
        lines.append(f"{ip} {name_prefix}-{index}")
    return lines


def ensure_host_lines(
    target_ips: Sequence[str],
    lines: Sequence[str],
    runner: CommandRunner,
    *,
    what: str = "Ensure /etc/hosts lines",
) -> None:
    """Append missing host lines on each target (grep -qxF || echo)."""
    targets = [ip for ip in target_ips if ip]
    entries = [line for line in lines if line.strip()]
    if not targets or not entries:
        return
    ensure = " && ".join(
        f"grep -qxF '{entry}' /etc/hosts || echo '{entry}' >> /etc/hosts" for entry in entries
    )
    logger.info(
        "Ensuring %s /etc/hosts line(s) on %s host(s)",
        len(entries),
        len(targets),
    )
    run_parallel(
        targets,
        lambda host: runner.run(
            host,
            ["bash", "-lc", f"touch /etc/hosts && {ensure}"],
        ),
        label=lambda host: host,
        what=what,
    )
