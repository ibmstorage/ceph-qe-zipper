"""KubeVirt VirtualMachine and CDI DataVolume CR builders."""

from __future__ import annotations

from typing import Any

from library.ocpvirt.names import cloudinit_secret_name, sanitize_k8s_name

KUBEVIRT_GROUP = "kubevirt.io"
KUBEVIRT_VERSION = "v1"
CDI_GROUP = "cdi.kubevirt.io"
CDI_VERSION = "v1beta1"
INSTANCETYPE_KIND = "VirtualMachineClusterInstancetype"
DEFAULT_ROOT_DISK = "80Gi"
DEFAULT_SECURE_BOOT = False


def image_source(image_name: str) -> dict[str, Any]:
    """Build a CDI DataVolume source from an image reference."""
    image = (image_name or "").strip()
    if not image:
        raise ValueError("image_name is required for OCP Virt provisioning")
    if image.startswith("datasource://"):
        rest = image[len("datasource://") :].strip("/")
        if "/" not in rest:
            raise ValueError("datasource image must be datasource://<namespace>/<name>")
        ns, name = rest.split("/", 1)
        if not ns or not name:
            raise ValueError("datasource image must be datasource://<namespace>/<name>")
        return {"_sourceRef": {"kind": "DataSource", "name": name, "namespace": ns}}
    if image.startswith(("http://", "https://")):
        return {"http": {"url": image}}
    if image.startswith("docker://"):
        return {"registry": {"url": image}}
    return {"registry": {"url": f"docker://{image}"}}


def resolve_image_name(image_name: str, datasources: dict[str, str] | None) -> str:
    """Expand short datasource://alias using the profile datasources map."""
    image = (image_name or "").strip()
    if not image.startswith("datasource://"):
        return image
    rest = image[len("datasource://") :].strip("/")
    if "/" in rest:
        return image
    mapping = datasources or {}
    if rest not in mapping:
        raise ValueError(
            f"unknown datasource alias {rest!r}; set datasources.{rest} in the ocpvirt profile"
        )
    return str(mapping[rest])


def build_datavolume_spec(
    name: str,
    storage_class: str,
    size: str,
    source: dict[str, Any] | None = None,
    access_modes: list[str] | None = None,
) -> dict[str, Any]:
    """Build a DataVolume template/spec body."""
    spec: dict[str, Any] = {
        "storage": {
            "accessModes": access_modes or ["ReadWriteOnce"],
            "resources": {"requests": {"storage": size}},
            "storageClassName": storage_class,
        }
    }
    if source:
        if "_sourceRef" in source:
            spec["sourceRef"] = source["_sourceRef"]
        else:
            spec["source"] = source
    else:
        spec["source"] = {"blank": {}}
    return {"metadata": {"name": name}, "spec": spec}


def build_cloudinit_userdata(*, ssh_authorized_keys: list[str]) -> str:
    """Minimal cloud-config so first SSH works before authorized_keys inject."""
    lines = [
        "#cloud-config",
        "disable_root: false",
        "ssh_pwauth: true",
        "chpasswd:",
        "  list: |",
        "    root:passwd",
        "  expire: false",
    ]
    keys = [key.strip() for key in ssh_authorized_keys if key.strip()]
    if keys:
        lines.append("ssh_authorized_keys:")
        lines.extend(f"  - {key}" for key in keys)
    return "\n".join(lines) + "\n"


def build_virtualmachine_cr(
    *,
    node_name: str,
    namespace: str,
    image_name: str,
    storage_class: str,
    network: str,
    root_disk_size: str,
    instancetype_name: str,
    cloudinit_secret: str,
    data_volume_names: list[str],
    access_modes: list[str] | None = None,
    labels: dict[str, str] | None = None,
    secure_boot: bool = DEFAULT_SECURE_BOOT,
) -> dict[str, Any]:
    """Build a KubeVirt VirtualMachine CR with root DV template and attached blank DVs."""
    if not instancetype_name:
        raise ValueError("instancetype_name (ocpvirt profile / instance_profile) is required")
    vm_name = sanitize_k8s_name(node_name)
    root_dv = f"{vm_name}-root"
    modes = access_modes or ["ReadWriteOnce"]
    secret = cloudinit_secret or cloudinit_secret_name(vm_name)

    disks: list[dict[str, Any]] = [
        {"name": "rootdisk", "disk": {"bus": "virtio"}},
        {"name": "cloudinitdisk", "disk": {"bus": "virtio"}},
    ]
    volumes: list[dict[str, Any]] = [
        {"name": "rootdisk", "dataVolume": {"name": root_dv}},
        {
            "name": "cloudinitdisk",
            "cloudInitNoCloud": {"secretRef": {"name": secret}},
        },
    ]
    for index, vol_name in enumerate(data_volume_names):
        disk_name = f"disk-{index}"
        disks.append({"name": disk_name, "disk": {"bus": "virtio"}})
        volumes.append({"name": disk_name, "dataVolume": {"name": vol_name}})

    if not network or network == "default":
        interfaces = [{"name": "default", "masquerade": {}}]
        networks = [{"name": "default", "pod": {}}]
    else:
        interfaces = [{"name": "default", "bridge": {}}]
        networks = [{"name": "default", "multus": {"networkName": network}}]

    meta_labels = {"app": "ceph-zypper", "zypper/node-name": vm_name}
    if labels:
        meta_labels.update(labels)

    return {
        "apiVersion": f"{KUBEVIRT_GROUP}/{KUBEVIRT_VERSION}",
        "kind": "VirtualMachine",
        "metadata": {
            "name": vm_name,
            "namespace": namespace,
            "labels": meta_labels,
        },
        "spec": {
            "running": True,
            "instancetype": {"kind": INSTANCETYPE_KIND, "name": instancetype_name},
            "dataVolumeTemplates": [
                build_datavolume_spec(
                    name=root_dv,
                    storage_class=storage_class,
                    size=root_disk_size or DEFAULT_ROOT_DISK,
                    source=image_source(image_name),
                    access_modes=modes,
                )
            ],
            "template": {
                "metadata": {"labels": {"kubevirt.io/domain": vm_name, "app": "ceph-zypper"}},
                "spec": {
                    "domain": {
                        "devices": {
                            "disks": disks,
                            "interfaces": interfaces,
                            "rng": {},
                        },
                        "features": {"smm": {"enabled": True}},
                        "firmware": {
                            "bootloader": {"efi": {"secureBoot": bool(secure_boot)}},
                        },
                    },
                    "networks": networks,
                    "volumes": volumes,
                },
            },
        },
    }


def data_disk_devices(volume_count: int) -> tuple[str, ...]:
    """Guest paths for blank data disks (root=vda, cloud-init=vdb, data from vdc)."""
    if volume_count < 1:
        return ()
    return tuple(f"/dev/vd{chr(ord('c') + index)}" for index in range(volume_count))
