"""Cloud provider surface. Real VPC SDK stays behind this protocol."""

from __future__ import annotations

from typing import Protocol

from library.ibmcloud.types import CloudIds, ProvisionedNode


class CloudProvider(Protocol):
    def lookup(self) -> CloudIds:
        """Resolve VPC, subnet, SG, SSH key, image, and zone."""

    def create_reserved_ip(self, name: str) -> tuple[str, str]:
        """Return (reserved_ip_id, address)."""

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

    def wait_ssh_ready(self, host: str, timeout: int = 600) -> None:
        """Block until TCP/22 accepts a connection."""

    def list_by_tag(self, env_name: str) -> dict[str, list[str]]:
        """Return resource ids keyed by kind: instances, reserved_ips, volumes."""

    def delete_instance(self, instance_id: str) -> None:
        """Delete a VSI."""

    def delete_reserved_ip(self, reserved_ip_id: str) -> None:
        """Delete a reserved IP."""

    def delete_volume(self, volume_id: str) -> None:
        """Delete an unattached volume."""
