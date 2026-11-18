"""Live NFS mount and small IO against CES endpoints from the client VSI."""

from __future__ import annotations

import pytest

from framework.fixtures.protocol_io import write_read_verify
from helpers.ssh import CommandRunner


@pytest.mark.sanity
@pytest.mark.ces
@pytest.mark.nfs
@pytest.mark.scale
def test_nfs_mount_write_read_on_ces_endpoint(
    nfs_mount: tuple[str, str],
    client_private_ip: str,
    ssh_runner: CommandRunner,
) -> None:
    """Mount first CES IP over NFS and verify a small write/read on the client."""
    ces_ip, mountpoint = nfs_mount
    name = write_read_verify(ssh_runner, client_private_ip, mountpoint, size_kib=64)
    remote = f"{mountpoint}/{name}"
    again = ssh_runner.run(client_private_ip, ["sha256sum", remote]).strip()
    assert again.split()[0]
    ssh_runner.run(
        client_private_ip,
        ["bash", "-lc", f"echo ok-{ces_ip} > {mountpoint}/.zypper-nfs-ok && sync"],
    )
