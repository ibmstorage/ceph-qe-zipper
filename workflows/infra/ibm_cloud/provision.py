"""Provision Scale and client VSIs from a ClusterSpec."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass

from constants.defaults import PROVISION_MAX_WORKERS, TAG_CLUSTER, TAG_ENV, TAG_ROLE
from framework.context.models import ClusterSpec, EnvContext, NodeSpec
from library.ibmcloud.provider import CloudProvider
from library.ibmcloud.types import CloudIds, ProvisionedCluster, ProvisionedNode

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _PendingVsi:
    name: str
    node_id: str
    role: str
    profile: str
    reserved_ip_id: str
    private_ip_hint: str
    volume_count: int
    volume_capacity_gb: int
    tags: dict[str, str]
    expected_devices: tuple[str, ...] = ()


def provision_cluster(
    env: EnvContext,
    cluster_id: str,
    provider: CloudProvider,
    *,
    cloud: CloudIds | None = None,
    max_workers: int = PROVISION_MAX_WORKERS,
    reuse: bool = True,
) -> ProvisionedCluster:
    """Create reserved IPs, then create VSIs and wait for SSH in parallel.

    By default (reuse=True), existing reserved IPs and VSIs with the expected
    names are kept. Pass reuse=False after a fresh teardown to force creates.
    """
    spec = env.clusters[cluster_id]
    resolved = cloud or provider.lookup()
    tags_base = {TAG_ENV: env.env_name, TAG_CLUSTER: cluster_id}
    if reuse:
        logger.info(
            "Continuing env=%s: existing VSIs/IPs with matching names will be reused",
            env.env_name,
        )
    else:
        logger.info("Fresh provision for env=%s: creating all VSIs/IPs", env.env_name)

    pending_scale = _reserve_scale_nodes(env, cluster_id, spec, provider, tags_base, reuse=reuse)
    pending_clients = _reserve_clients(env, cluster_id, provider, tags_base, reuse=reuse)
    pending = pending_scale + pending_clients
    logger.info(
        "Provisioning %s VSI(s) in parallel (max_workers=%s reuse=%s)",
        len(pending),
        min(max_workers, max(len(pending), 1)),
        reuse,
    )

    created = _create_and_wait_parallel(
        provider, resolved, pending, max_workers=max_workers, reuse=reuse
    )
    by_name = {node.name: node for node in created}
    nodes = tuple(_with_devices(by_name[item.name], item) for item in pending_scale)
    clients = tuple(by_name[item.name] for item in pending_clients)

    ces_ips: list[str] = []
    ces_rip_ids: list[str] = []
    for index in range(spec.ces.address_count):
        rip_name = f"{env.env_name}-{cluster_id}-ces-{index}"
        rip_id, address = _ensure_reserved_ip(provider, rip_name, reuse=reuse)
        logger.info("CES IP %s → %s", rip_name, address)
        ces_ips.append(address)
        ces_rip_ids.append(rip_id)

    _bind_ces_ips_to_protocol_nodes(
        provider,
        spec,
        nodes,
        ces_reserved_ip_ids=tuple(ces_rip_ids),
        ces_addresses=tuple(ces_ips),
    )

    return ProvisionedCluster(
        env_name=env.env_name,
        cluster_id=cluster_id,
        nodes=nodes,
        clients=clients,
        ces_addresses=tuple(ces_ips),
        ces_reserved_ip_ids=tuple(ces_rip_ids),
        cloud=resolved,
        tags=tags_base,
    )


def _bind_ces_ips_to_protocol_nodes(
    provider: CloudProvider,
    spec: ClusterSpec,
    nodes: tuple[ProvisionedNode, ...],
    *,
    ces_reserved_ip_ids: tuple[str, ...],
    ces_addresses: tuple[str, ...],
) -> None:
    """
    Bind each CES reserved IP as a VPC secondary on a protocol node VNI.

    Distribution matches toolkit even-coverage: ces[i] → protocol_nodes[i].
    Without this bind, Scale may add the alias in-guest but the VPC fabric
    never delivers packets (ARP / Destination Host Unreachable).
    """
    protocol_nodes = spec.protocol_nodes()
    if not protocol_nodes or not ces_reserved_ip_ids:
        return
    if len(ces_reserved_ip_ids) != len(protocol_nodes):
        raise RuntimeError(
            f"{spec.cluster_id}: CES IP count ({len(ces_reserved_ip_ids)}) must equal "
            f"protocol node count ({len(protocol_nodes)}) for secondary bind"
        )
    by_id = {node.node_id: node for node in nodes}
    for index, protocol in enumerate(protocol_nodes):
        provisioned = by_id.get(protocol.id)
        if provisioned is None or not provisioned.instance_id:
            raise RuntimeError(f"{spec.cluster_id}: protocol node {protocol.id} not provisioned")
        rip_id = ces_reserved_ip_ids[index]
        address = ces_addresses[index] if index < len(ces_addresses) else ""
        logger.info(
            "CES VPC bind: %s (%s) ← secondary %s (%s)",
            provisioned.name,
            provisioned.instance_id,
            address or rip_id,
            rip_id,
        )
        provider.enable_ip_spoofing(provisioned.instance_id)
        provider.bind_secondary_ip(provisioned.instance_id, rip_id)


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


def _ensure_reserved_ip(provider: CloudProvider, name: str, *, reuse: bool) -> tuple[str, str]:
    if reuse:
        found = provider.find_reserved_ip_by_name(name)
        if found is not None:
            logger.info("Reusing reserved IP %s → %s", name, found[1])
            return found
    rip_id, address = provider.create_reserved_ip(name)
    logger.info("Reserved IP %s → %s", name, address)
    return rip_id, address


def _reserve_scale_nodes(
    env: EnvContext,
    cluster_id: str,
    spec: ClusterSpec,
    provider: CloudProvider,
    tags_base: dict[str, str],
    *,
    reuse: bool,
) -> list[_PendingVsi]:
    pending: list[_PendingVsi] = []
    for node in spec.nodes:
        name = f"{env.env_name}-{cluster_id}-{node.id}"
        rip_id, address = _ensure_reserved_ip(provider, f"{name}-ip", reuse=reuse)
        pending.append(
            _PendingVsi(
                name=name,
                node_id=node.id,
                role="scale",
                profile=node.instance_profile or "bx2-8x32",
                reserved_ip_id=rip_id,
                private_ip_hint=address,
                volume_count=len(node.volumes),
                volume_capacity_gb=node.volumes[0].capacity_gb if node.volumes else 0,
                tags={**tags_base, TAG_ROLE: "scale", "node-id": node.id},
                expected_devices=_expected_devices(node, provider),
            )
        )
    return pending


def _reserve_clients(
    env: EnvContext,
    cluster_id: str,
    provider: CloudProvider,
    tags_base: dict[str, str],
    *,
    reuse: bool,
) -> list[_PendingVsi]:
    pending: list[_PendingVsi] = []
    for client_id, client in env.clients.items():
        role = "gpfs-client" if client.access == "gpfs" else "client"
        for index in range(client.count):
            name = f"{env.env_name}-{cluster_id}-{client_id}-{index}"
            rip_id, address = _ensure_reserved_ip(provider, f"{name}-ip", reuse=reuse)
            pending.append(
                _PendingVsi(
                    name=name,
                    node_id=f"{client_id}-{index}",
                    role=role,
                    profile="bx2-2x8",
                    reserved_ip_id=rip_id,
                    private_ip_hint=address,
                    volume_count=0,
                    volume_capacity_gb=0,
                    tags={
                        **tags_base,
                        TAG_ROLE: role,
                        "node-id": f"{client_id}-{index}",
                        "client-access": client.access,
                    },
                )
            )
    return pending


def _expected_devices(node: NodeSpec, provider: CloudProvider) -> tuple[str, ...]:
    if not node.volumes:
        return ()
    count = len(node.volumes)
    custom = getattr(provider, "data_disk_devices", None)
    if callable(custom):
        return tuple(custom(count))
    return tuple(f"/dev/vd{chr(ord('b') + index)}" for index in range(count))


def _with_devices(provisioned: ProvisionedNode, pending: _PendingVsi) -> ProvisionedNode:
    if provisioned.devices or not pending.expected_devices:
        return provisioned
    return ProvisionedNode(
        node_id=provisioned.node_id,
        name=provisioned.name,
        instance_id=provisioned.instance_id,
        private_ip=provisioned.private_ip,
        reserved_ip_id=provisioned.reserved_ip_id or pending.reserved_ip_id,
        role=provisioned.role,
        volume_ids=provisioned.volume_ids,
        devices=pending.expected_devices,
    )


def _create_and_wait_parallel(
    provider: CloudProvider,
    cloud: CloudIds,
    pending: list[_PendingVsi],
    *,
    max_workers: int,
    reuse: bool,
) -> list[ProvisionedNode]:
    if not pending:
        return []
    workers = min(max_workers, len(pending))
    results: list[ProvisionedNode] = []
    errors: list[BaseException] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(_create_or_reuse_one_vsi, provider, cloud, item, reuse=reuse): item.name
            for item in pending
        }
        for future in as_completed(futures):
            name = futures[future]
            try:
                results.append(future.result())
            except BaseException as exc:  # noqa: BLE001 — collect all failures
                logger.error("Provision failed for %s: %s", name, exc)
                errors.append(exc)
    if errors:
        raise RuntimeError(
            f"Parallel provision failed for {len(errors)} VSI(s); first error: {errors[0]}"
        ) from errors[0]
    return results


def _create_or_reuse_one_vsi(
    provider: CloudProvider,
    cloud: CloudIds,
    item: _PendingVsi,
    *,
    reuse: bool,
) -> ProvisionedNode:
    if reuse:
        existing = provider.find_instance_by_name(item.name)
        if existing is not None:
            logger.info(
                "Reusing VSI %s instance_id=%s private_ip=%s",
                item.name,
                existing.instance_id,
                existing.private_ip or item.private_ip_hint,
            )
            provisioned = provider.wait_instance_running(existing.instance_id, name=item.name)
            provisioned = ProvisionedNode(
                node_id=item.node_id,
                name=item.name,
                instance_id=provisioned.instance_id,
                private_ip=provisioned.private_ip or item.private_ip_hint,
                reserved_ip_id=provisioned.reserved_ip_id or item.reserved_ip_id,
                role=item.role,
                volume_ids=provisioned.volume_ids,
                devices=provisioned.devices or item.expected_devices,
            )
            host = provisioned.private_ip or item.private_ip_hint
            provider.wait_ssh_ready(host)
            logger.info("Ready (reused): %s at %s", item.name, host)
            return provisioned

    logger.info(
        "Starting create for %s (role=%s, reserved_ip=%s)",
        item.name,
        item.role,
        item.private_ip_hint,
    )
    provisioned = provider.create_vsi(
        name=item.name,
        profile=item.profile,
        image_id=cloud.image_id,
        zone=cloud.zone,
        reserved_ip_id=item.reserved_ip_id,
        volume_count=item.volume_count,
        volume_capacity_gb=item.volume_capacity_gb,
        tags=item.tags,
    )
    host = provisioned.private_ip or item.private_ip_hint
    provider.wait_ssh_ready(host)
    logger.info("Ready: %s at %s", item.name, host)
    return provisioned
