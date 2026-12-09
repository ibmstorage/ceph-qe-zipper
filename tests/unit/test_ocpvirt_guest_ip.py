"""Unit tests for OCP Virt guest IP selection."""

from __future__ import annotations

from library.ocpvirt.api import OcpVirtProvider


def test_pick_guest_ipv4_skips_link_local() -> None:
    ifaces = [
        {
            "ipAddress": "fe80::2d:d0ff:fe09:490c",
            "ipAddresses": ["fe80::2d:d0ff:fe09:490c"],
        }
    ]
    assert OcpVirtProvider._pick_guest_ipv4(ifaces) == ""


def test_pick_guest_ipv4_prefers_routable_v4() -> None:
    ifaces = [
        {
            "ipAddress": "fe80::1,192.168.14.154",
            "ipAddresses": ["fe80::1", "192.168.14.154"],
        }
    ]
    assert OcpVirtProvider._pick_guest_ipv4(ifaces) == "192.168.14.154"


def test_pick_guest_ipv4_ignores_link_local_v4() -> None:
    ifaces = [{"ipAddresses": ["169.254.1.1", "10.0.0.5"]}]
    assert OcpVirtProvider._pick_guest_ipv4(ifaces) == "10.0.0.5"


def test_ocpvirt_data_disk_devices_skip_cloudinit() -> None:
    assert OcpVirtProvider.data_disk_devices(3) == ("/dev/vdc", "/dev/vdd", "/dev/vde")
