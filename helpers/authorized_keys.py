"""Resolve local public keys and install them on provisioned hosts."""

from __future__ import annotations

import logging
import tempfile
from collections.abc import Sequence
from pathlib import Path

from helpers.parallel import run_parallel
from helpers.ssh import CommandRunner

logger = logging.getLogger(__name__)


def resolve_public_key_paths(
    *,
    configured: Sequence[str] = (),
    private_key: str = "",
) -> list[Path]:
    """Return .pub paths from config (must exist) plus an optional private-key sibling.

    Explicitly configured paths are required on the local machine. A missing path
    raises FileNotFoundError before any cloud resources are created.
    """
    paths: list[Path] = []
    seen: set[Path] = set()
    for raw in configured:
        path = Path(str(raw)).expanduser().resolve()
        if path in seen:
            continue
        if not path.is_file():
            raise FileNotFoundError(
                f"SSH public key not found on this machine: {path}. "
                "Fix ssh_authorized_keys / --ssh-public-key before deploy."
            )
        seen.add(path)
        paths.append(path)
    if private_key:
        # id_rsa → id_rsa.pub; same for any other private key path.
        sibling = Path(str(Path(private_key).expanduser()) + ".pub").expanduser().resolve()
        if sibling.is_file() and sibling not in seen:
            seen.add(sibling)
            paths.append(sibling)
    return paths


def load_public_key_lines(paths: Sequence[Path]) -> list[str]:
    """Read unique non-comment public key lines from the given files."""
    lines: list[str] = []
    seen: set[str] = set()
    for path in paths:
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line in seen:
                continue
            seen.add(line)
            lines.append(line)
    return lines


def precheck_public_keys(
    *,
    configured: Sequence[str] = (),
    private_key: str = "",
) -> list[str]:
    """Validate local .pub files exist and contain keys. Call before provisioning."""
    seen: set[Path] = set()
    for raw in configured:
        path = Path(str(raw)).expanduser().resolve()
        if path in seen:
            continue
        if not path.is_file():
            raise FileNotFoundError(
                f"SSH public key not found on this machine: {path}. "
                "Fix ssh_authorized_keys / --ssh-public-key before deploy."
            )
        seen.add(path)
        if not load_public_key_lines([path]):
            raise ValueError(
                f"SSH public key file has no usable key lines: {path}. "
                "Fix the file before deploy."
            )
    paths = resolve_public_key_paths(configured=configured, private_key=private_key)
    return load_public_key_lines(paths)


def inject_authorized_keys(
    hosts: Sequence[str],
    public_keys: Sequence[str],
    runner: CommandRunner,
) -> None:
    """Append public key lines to /root/.ssh/authorized_keys on each host."""
    if not public_keys:
        return
    targets = [host for host in hosts if host]
    if not targets:
        return
    run_parallel(
        targets,
        lambda host: _inject_one_host(host, public_keys, runner),
        label=lambda host: host,
        what="Local SSH authorized_keys inject",
    )


def _inject_one_host(
    host: str,
    public_keys: Sequence[str],
    runner: CommandRunner,
) -> None:
    logger.info("Installing %s local SSH public key(s) on %s", len(public_keys), host)
    runner.run(
        host,
        [
            "bash",
            "-lc",
            "install -d -m 700 /root/.ssh && "
            "touch /root/.ssh/authorized_keys && "
            "chmod 600 /root/.ssh/authorized_keys",
        ],
    )
    runner.run(host, ["mkdir", "-p", "/root/.ceph-zypper"])
    for index, line in enumerate(public_keys):
        remote = f"/root/.ceph-zypper/ak-{index}.pub"
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            suffix=".pub",
            delete=False,
        ) as handle:
            handle.write(line + "\n")
            local = handle.name
        try:
            runner.put(host, local, remote)
        finally:
            Path(local).unlink(missing_ok=True)
        runner.run(
            host,
            [
                "bash",
                "-lc",
                (
                    f"KEY=$(cat {remote}) && "
                    'grep -qxF "$KEY" /root/.ssh/authorized_keys || '
                    f"cat {remote} >> /root/.ssh/authorized_keys && "
                    f"rm -f {remote}"
                ),
            ],
        )
