"""Provision Scale and client VSIs from a ClusterSpec."""

from __future__ import annotations

import logging

from constants.defaults import TAG_CLUSTER, TAG_ENV, TAG_ROLE
from framework.context.models import ClusterSpec, EnvContext
from library.ibmcloud.provider import CloudProvider
from library.ibmcloud.types import ProvisionedCluster, ProvisionedNode

logger = logging.getLogger(__name__)


def provision_cluster(
    env: EnvContext,
    cluster_id: str,
    provider: CloudProvider,
) -> ProvisionedCluster:
    """Create reserved IPs and VSIs for one cluster and its clients."""
    spec = env.clusters[cluster_id]
    cloud = provider.lookup()
    tags_base = {TAG_ENV: env.env_name, TAG_CLUSTER: cluster_id}
    nodes: list[ProvisionedNode] = []
    for node in spec.nodes:
        name = f"{env.env_name}-{cluster_id}-{node.id}"
        rip_id, address = provider.create_reserved_ip(f"{name}-ip")
        logger.info("Reserved IP for %s → %s", name, address)
        provisioned = provider.create_vsi(
            name=name,
            profile=node.instance_profile or "bx2-8x32",
            image_id=cloud.image_id,
            zone=cloud.zone,
            reserved_ip_id=rip_id,
            volume_count=len(node.volumes),
            volume_capacity_gb=node.volumes[0].capacity_gb if node.volumes else 0,
            tags={**tags_base, TAG_ROLE: "scale", "node-id": node.id},
        )
        provider.wait_ssh_ready(provisioned.private_ip)
        if not provisioned.devices and node.volumes:
            provisioned = ProvisionedNode(
                node_id=provisioned.node_id,
                name=provisioned.name,
                instance_id=provisioned.instance_id,
                private_ip=provisioned.private_ip,
                reserved_ip_id=provisioned.reserved_ip_id,
                role=provisioned.role,
                volume_ids=provisioned.volume_ids,
                devices=tuple(
                    f"/dev/vd{chr(ord('b') + index)}" for index in range(len(node.volumes))
                ),
            )
        nodes.append(provisioned)

    clients: list[ProvisionedNode] = []
    for client_id, client in env.clients.items():
        for index in range(client.count):
            name = f"{env.env_name}-{cluster_id}-{client_id}-{index}"
            rip_id, address = provider.create_reserved_ip(f"{name}-ip")
            logger.info("Reserved IP for client %s → %s", name, address)
            provisioned = provider.create_vsi(
                name=name,
                profile="bx2-2x8",
                image_id=cloud.image_id,
                zone=cloud.zone,
                reserved_ip_id=rip_id,
                volume_count=0,
                volume_capacity_gb=0,
                tags={**tags_base, TAG_ROLE: "client", "node-id": f"{client_id}-{index}"},
            )
            provider.wait_ssh_ready(provisioned.private_ip)
            clients.append(provisioned)

    ces_ips: list[str] = []
    ces_rip_ids: list[str] = []
    for index in range(spec.ces.address_count):
        rip_id, address = provider.create_reserved_ip(f"{env.env_name}-{cluster_id}-ces-{index}")
        ces_ips.append(address)
        ces_rip_ids.append(rip_id)

    return ProvisionedCluster(
        env_name=env.env_name,
        cluster_id=cluster_id,
        nodes=tuple(nodes),
        clients=tuple(clients),
        ces_addresses=tuple(ces_ips),
        ces_reserved_ip_ids=tuple(ces_rip_ids),
        cloud=cloud,
        tags=tags_base,
    )


def apply_endpoints(spec: ClusterSpec, provisioned: ProvisionedCluster) -> None:
    """Fill hostname, private IP, CES addresses, and device paths on the ClusterSpec."""
    by_id = {node.node_id: node for node in provisioned.nodes}
    for node in spec.nodes:
        found = by_id[node.id]
        node.hostname = found.name
        node.private_ip = found.private_ip
        if found.devices:
            for volume, device in zip(node.volumes, found.devices, strict=False):
                volume.device = device
    spec.ces.addresses = provisioned.ces_addresses
