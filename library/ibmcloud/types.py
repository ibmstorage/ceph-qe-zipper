"""Shared resource records for IBM Cloud provision and teardown."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class CloudIds:
    vpc_id: str
    subnet_id: str
    security_group_id: str
    ssh_key_ids: tuple[str, ...]
    image_id: str
    zone: str
    resource_group_id: str

    @property
    def ssh_key_id(self) -> str:
        """First IBM Cloud SSH key id (compat for callers that expect one)."""
        if not self.ssh_key_ids:
            raise ValueError("no IBM Cloud SSH key ids resolved")
        return self.ssh_key_ids[0]


@dataclass
class ProvisionedNode:
    node_id: str
    name: str
    instance_id: str
    private_ip: str
    reserved_ip_id: str
    role: str
    volume_ids: tuple[str, ...] = ()
    devices: tuple[str, ...] = ()


@dataclass
class ProvisionedCluster:
    env_name: str
    cluster_id: str
    nodes: tuple[ProvisionedNode, ...]
    clients: tuple[ProvisionedNode, ...]
    ces_addresses: tuple[str, ...]
    ces_reserved_ip_ids: tuple[str, ...]
    cloud: CloudIds
    tags: dict[str, str] = field(default_factory=dict)
