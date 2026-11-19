"""NFS mount tries CES IPs sequentially until one succeeds."""

from __future__ import annotations

import pytest

from framework.fixtures.protocol_io import mount_nfs_with_ces_fallback
from helpers.ssh import RecordingRunner


class _MountFallbackRunner(RecordingRunner):
    def __init__(self, *, fail_ips: set[str]) -> None:
        super().__init__()
        self._fail_ips = fail_ips

    def run(self, host: str, argv: list[str], *, secret: bool = False) -> str:
        # Record via RecordingRunner first, then fail selected CES IPs.
        if argv and argv[0] == "mount" and "-t" in argv and "nfs" in argv:
            target = next(
                (part for part in argv if ":" in part and not part.startswith("-")),
                "",
            )
            ces_ip = target.split(":", 1)[0]
            out = super().run(host, argv, secret=secret)
            if ces_ip in self._fail_ips:
                raise RuntimeError(f"mount.nfs: Connection timed out ({ces_ip})")
            return out
        if argv[:2] == ["umount", "-f"]:
            return super().run(host, argv, secret=secret)
        return super().run(host, argv, secret=secret)


def test_mount_nfs_uses_first_working_ces_ip() -> None:
    runner = _MountFallbackRunner(fail_ips={"192.0.2.10"})
    ces_ip = mount_nfs_with_ces_fallback(
        runner,
        "10.0.0.50",
        ces_addresses=("192.0.2.10", "192.0.2.11", "192.0.2.12"),
        export_path="/ibm/scale_volume/export",
        mountpoint="/mnt/ceph-zypper/nfs-test",
    )
    assert ces_ip == "192.0.2.11"
    mounts = [call[1] for call in runner.calls if call[1] and call[1][0] == "mount"]
    assert len(mounts) == 2
    assert mounts[0][-2] == "192.0.2.10:/ibm/scale_volume/export"
    assert mounts[1][-2] == "192.0.2.11:/ibm/scale_volume/export"


def test_mount_nfs_raises_when_all_ces_ips_fail() -> None:
    runner = _MountFallbackRunner(fail_ips={"192.0.2.10", "192.0.2.11"})
    with pytest.raises(RuntimeError, match="NFS mount failed on all CES IPs"):
        mount_nfs_with_ces_fallback(
            runner,
            "10.0.0.50",
            ces_addresses=("192.0.2.10", "192.0.2.11"),
            export_path="/ibm/scale_volume/export",
            mountpoint="/mnt/ceph-zypper/nfs-test",
        )


def test_mount_nfs_rejects_empty_address_list() -> None:
    with pytest.raises(RuntimeError, match="no CES addresses"):
        mount_nfs_with_ces_fallback(
            RecordingRunner(),
            "10.0.0.50",
            ces_addresses=(),
            export_path="/ibm/scale_volume/export",
            mountpoint="/mnt/ceph-zypper/nfs-test",
        )
