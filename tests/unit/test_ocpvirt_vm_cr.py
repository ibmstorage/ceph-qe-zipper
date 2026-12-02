"""Unit tests for OCP Virt CR builders (no cluster / kubernetes client required)."""

from __future__ import annotations

import pytest

from library.ocpvirt.names import sanitize_k8s_name
from library.ocpvirt.vm_cr import (
    build_cloudinit_userdata,
    build_virtualmachine_cr,
    data_disk_devices,
    image_source,
    resolve_image_name,
)


def test_sanitize_k8s_name() -> None:
    assert sanitize_k8s_name("My_Env-Scale.1") == "my-env-scale-1"


def test_resolve_image_alias() -> None:
    datasources = {"rhel9": "datasource://openshift-virtualization-os-images/rhel9"}
    assert resolve_image_name("datasource://rhel9", datasources) == datasources["rhel9"]
    assert image_source(datasources["rhel9"])["_sourceRef"]["name"] == "rhel9"


def test_build_vm_cr_multus_and_data_disks() -> None:
    body = build_virtualmachine_cr(
        node_name="demo-scale-1-n1",
        namespace="ceph-core--runtime-int",
        image_name="datasource://openshift-virtualization-os-images/rhel9",
        storage_class="rh-restricted-nfs",
        network="ceph-public",
        root_disk_size="80Gi",
        instancetype_name="o1.large",
        cloudinit_secret="demo-scale-1-n1-cloudinit",
        data_volume_names=["demo-scale-1-n1-vol-0", "demo-scale-1-n1-vol-1"],
        labels={"zypper-env": "demo"},
    )
    assert body["kind"] == "VirtualMachine"
    assert body["metadata"]["name"] == "demo-scale-1-n1"
    assert body["spec"]["instancetype"]["name"] == "o1.large"
    networks = body["spec"]["template"]["spec"]["networks"]
    assert networks[0]["multus"]["networkName"] == "ceph-public"
    disks = body["spec"]["template"]["spec"]["domain"]["devices"]["disks"]
    assert len(disks) == 4  # root + cloudinit + 2 data


def test_data_disk_devices_skip_cloudinit() -> None:
    assert data_disk_devices(3) == ("/dev/vdc", "/dev/vdd", "/dev/vde")


def test_cloudinit_includes_keys() -> None:
    text = build_cloudinit_userdata(ssh_authorized_keys=["ssh-ed25519 AAAA test@host"])
    assert "ssh-ed25519 AAAA test@host" in text
    assert "disable_root: false" in text


def test_image_source_requires_full_datasource() -> None:
    with pytest.raises(ValueError, match="datasource"):
        image_source("datasource://onlyalias")
