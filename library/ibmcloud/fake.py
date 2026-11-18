"""In-memory IBM Cloud provider for unit tests."""

from __future__ import annotations

import threading

from constants.defaults import TAG_ROLE
from library.ibmcloud.types import CloudIds, ProvisionedNode


class FakeCloudProvider:
    """Creates deterministic IDs and addresses. No network calls."""

    def __init__(self) -> None:
        self.instances: dict[str, ProvisionedNode] = {}
        self.reserved_ips: dict[str, str] = {}
        self.volumes: dict[str, str] = {}
        self.deleted_instances: list[str] = []
        self.deleted_ips: list[str] = []
        self.secondary_ip_binds: list[tuple[str, str]] = []
        self.ip_spoofing_enabled: list[str] = []
        self._ip_seq = 10
        self._lock = threading.Lock()
        self._ids = CloudIds(
            vpc_id="vpc-1",
            subnet_id="subnet-1",
            security_group_id="sg-1",
            ssh_key_ids=("key-1",),
            image_id="image-1",
            zone="eu-de-1",
            resource_group_id="rg-1",
        )

    def lookup(self) -> CloudIds:
        return self._ids

    def create_reserved_ip(self, name: str) -> tuple[str, str]:
        with self._lock:
            self._ip_seq += 1
            address = f"10.240.0.{self._ip_seq}"
            rip_id = f"rip-{name}"
            self.reserved_ips[rip_id] = address
            return rip_id, address

    def find_reserved_ip_by_name(self, name: str) -> tuple[str, str] | None:
        with self._lock:
            rip_id = f"rip-{name}"
            address = self.reserved_ips.get(rip_id)
            if address is None:
                return None
            return rip_id, address

    def create_vsi(
        self,
        *,
        name: str,
        profile: str,
        image_id: str,
        zone: str,
        reserved_ip_id: str,
        volume_count: int,
        volume_capacity_gb: int,
        tags: dict[str, str],
    ) -> ProvisionedNode:
        del profile, image_id, zone, volume_capacity_gb
        with self._lock:
            address = self.reserved_ips[reserved_ip_id]
            volume_ids = tuple(f"vol-{name}-{index}" for index in range(volume_count))
            for volume_id in volume_ids:
                self.volumes[volume_id] = name
            devices = tuple(f"/dev/vd{chr(ord('b') + index)}" for index in range(volume_count))
            node = ProvisionedNode(
                node_id=tags.get("node-id", name),
                name=name,
                instance_id=f"ins-{name}",
                private_ip=address,
                reserved_ip_id=reserved_ip_id,
                role=tags.get(TAG_ROLE, "scale"),
                volume_ids=volume_ids,
                devices=devices,
            )
            self.instances[node.instance_id] = node
            return node

    def find_instance_by_name(self, name: str) -> ProvisionedNode | None:
        with self._lock:
            for node in self.instances.values():
                if node.name == name:
                    return node
            return None

    def wait_instance_running(self, instance_id: str, *, name: str = "") -> ProvisionedNode:
        del name
        with self._lock:
            node = self.instances.get(instance_id)
            if node is None:
                raise RuntimeError(f"unknown instance {instance_id}")
            return node

    def wait_ssh_ready(self, host: str, timeout: int = 600) -> None:
        del host, timeout

    def list_by_tag(self, env_name: str) -> dict[str, list[str]]:
        prefix = f"{env_name}-"
        return {
            "instances": [
                instance_id
                for instance_id, node in self.instances.items()
                if node.name.startswith(prefix)
            ],
            "reserved_ips": [
                rip_id for rip_id in self.reserved_ips if rip_id.startswith(f"rip-{prefix}")
            ],
            "volumes": [
                volume_id for volume_id, owner in self.volumes.items() if owner.startswith(prefix)
            ],
        }

    def delete_instance(self, instance_id: str) -> None:
        with self._lock:
            self.instances.pop(instance_id, None)
            self.deleted_instances.append(instance_id)

    def wait_instances_deleted(
        self,
        instance_ids: list[str],
        *,
        timeout: int = 900,
    ) -> None:
        del timeout
        with self._lock:
            remaining = [item for item in instance_ids if item in self.instances]
        if remaining:
            raise TimeoutError(f"Instances not deleted: {', '.join(remaining)}")

    def delete_reserved_ip(self, reserved_ip_id: str) -> None:
        with self._lock:
            if reserved_ip_id not in self.reserved_ips:
                return
            self.reserved_ips.pop(reserved_ip_id, None)
            self.deleted_ips.append(reserved_ip_id)

    def delete_volume(self, volume_id: str) -> None:
        with self._lock:
            self.volumes.pop(volume_id, None)

    def enable_ip_spoofing(self, instance_id: str) -> None:
        with self._lock:
            if instance_id not in self.ip_spoofing_enabled:
                self.ip_spoofing_enabled.append(instance_id)

    def bind_secondary_ip(self, instance_id: str, reserved_ip_id: str) -> None:
        with self._lock:
            if instance_id not in self.instances:
                raise RuntimeError(f"unknown instance {instance_id}")
            if reserved_ip_id not in self.reserved_ips:
                raise RuntimeError(f"unknown reserved IP {reserved_ip_id}")
            pair = (instance_id, reserved_ip_id)
            if pair not in self.secondary_ip_binds:
                self.secondary_ip_binds.append(pair)
