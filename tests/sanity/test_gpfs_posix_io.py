"""Live POSIX IO on a dedicated Scale client (GPFS mount), not CES NFS/SMB."""

from __future__ import annotations

import pytest

from framework.fixtures.protocol_io import write_read_verify
from helpers.ssh import CommandRunner


@pytest.mark.sanity
@pytest.mark.gpfs
@pytest.mark.scale
def test_gpfs_posix_write_read_on_scale_client(
    gpfs_client_private_ip: str,
    filesystem_mount: str,
    ssh_runner: CommandRunner,
) -> None:
    """Write/read on the GPFS mount of an access=gpfs client VSI."""
    check = ssh_runner.run(
        gpfs_client_private_ip,
        ["bash", "-lc", f"mountpoint -q {filesystem_mount} && echo mounted || echo missing"],
    )
    if "mounted" not in check:
        pytest.fail(f"GPFS mount missing at {filesystem_mount} on {gpfs_client_private_ip}")
    name = write_read_verify(
        ssh_runner,
        gpfs_client_private_ip,
        filesystem_mount,
        size_kib=64,
    )
    remote = f"{filesystem_mount}/{name}"
    again = ssh_runner.run(gpfs_client_private_ip, ["sha256sum", remote]).strip()
    assert again.split()[0]
