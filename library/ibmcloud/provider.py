"""Cloud provider surface. Real VPC SDK stays behind this protocol."""

from __future__ import annotations

from typing import Protocol

from library.ibmcloud.types import CloudIds, ProvisionedNode


class CloudProvider(Protocol):
    def lookup(self) -> CloudIds:
        """Resolve VPC, subnet, SG, SSH key, image, and zone."""

    def create_reserved_ip(self, name: str) -> tuple[str, str]:
        """Return (reserved_ip_id, address)."""

    def find_reserved_ip_by_name(self, name: str) -> tuple[str, str] | None:
        """Return (reserved_ip_id, address) when a reserved IP with this name exists."""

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
        """Create a VSI, wait until running, return ids and the private IP."""

    def find_instance_by_name(self, name: str) -> ProvisionedNode | None:
        """Return a running/starting instance with this name, or None."""

    def wait_instance_running(self, instance_id: str, *, name: str = "") -> ProvisionedNode:
        """Wait until the instance is running and return an updated node record."""

    def wait_ssh_ready(self, host: str, timeout: int = 600) -> None:
        """Block until TCP/22 accepts a connection."""

    def list_by_tag(self, env_name: str) -> dict[str, list[str]]:
        """Return resource ids keyed by kind: instances, reserved_ips, volumes."""

    def delete_instance(self, instance_id: str) -> None:
        """Delete a VSI."""

    def wait_instances_deleted(
        self,
        instance_ids: list[str],
        *,
        timeout: int = 900,
    ) -> None:
        """Block until the given instance ids are gone from the VPC API."""

    def delete_reserved_ip(self, reserved_ip_id: str) -> None:
        """Delete a reserved IP. Raises if the API rejects the delete."""

    def delete_volume(self, volume_id: str) -> None:
        """Delete an unattached volume. Raises if the API rejects the delete."""

    def enable_ip_spoofing(self, instance_id: str) -> None:
        """Allow CES aliases / secondary IPs on the instance primary NIC or VNI."""

    def bind_secondary_ip(self, instance_id: str, reserved_ip_id: str) -> None:
        """Bind a reserved IP as a secondary address on the instance primary VNI."""
