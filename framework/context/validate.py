"""Shape checks for a cluster spec. Replica 2 is a placement rule, not an extra CLI flag."""

from __future__ import annotations

from constants.defaults import PROTOCOLS, NodeRole
from framework.context.errors import ContextError
from framework.context.models import ClusterSpec, EnvContext
from framework.context.nsd import build_nsds


def validate_env(env: EnvContext) -> None:
    if not env.env_name:
        raise ContextError("env_name is required")
    if not env.clusters:
        raise ContextError("context.clusters must contain at least one cluster")
    for spec in env.clusters.values():
        validate_cluster(spec)
    for client in env.clients.values():
        _validate_client(client)


def validate_cluster(spec: ClusterSpec) -> None:
    if spec.platform != "scale":
        raise ContextError(f"{spec.cluster_id}: platform must be 'scale'")
    if not spec.nodes:
        raise ContextError(f"{spec.cluster_id}: nodes must not be empty")
    ids = [node.id for node in spec.nodes]
    if len(ids) != len(set(ids)):
        raise ContextError(f"{spec.cluster_id}: node ids must be unique")
    for node in spec.nodes:
        for role in node.roles:
            if not isinstance(role, NodeRole):
                raise ContextError(f"{spec.cluster_id}: unknown role on {node.id}")
        if node.failure_group < 1:
            raise ContextError(f"{spec.cluster_id}: failure_group on {node.id} must be >= 1")
    spec.admin_node()
    _validate_filesystem(spec)
    _validate_ces(spec)
    _validate_replication(spec)


def require_endpoints(spec: ClusterSpec) -> None:
    """Toolkit execution needs IPs, hostnames, devices, and CES addresses."""
    validate_cluster(spec)
    admin = spec.admin_node()
    if not admin.private_ip:
        raise ContextError(f"{spec.cluster_id}: admin node {admin.id} has no private_ip")
    for node in spec.nodes:
        if not node.hostname:
            raise ContextError(f"{spec.cluster_id}: node {node.id} has no hostname")
    for nsd in build_nsds(spec):
        if not nsd.device:
            raise ContextError(f"{spec.cluster_id}: NSD on {nsd.primary} has no device path")
    if spec.ces.protocols and len(spec.ces.addresses) != spec.ces.address_count:
        raise ContextError(
            f"{spec.cluster_id}: expected {spec.ces.address_count} CES addresses, "
            f"found {len(spec.ces.addresses)}"
        )


def _validate_filesystem(spec: ClusterSpec) -> None:
    fs = spec.filesystem
    if not fs.name:
        raise ContextError(f"{spec.cluster_id}: filesystem name is required")
    if not fs.mount.startswith("/"):
        raise ContextError(f"{spec.cluster_id}: filesystem mount must be an absolute path")
    for label, value in (
        ("data_replicas", fs.data_replicas),
        ("metadata_replicas", fs.metadata_replicas),
    ):
        if value not in (1, 2):
            raise ContextError(f"{spec.cluster_id}: {label} must be 1 or 2")


def _validate_ces(spec: ClusterSpec) -> None:
    ces = spec.ces
    unknown = [protocol for protocol in ces.protocols if protocol not in PROTOCOLS]
    if unknown:
        raise ContextError(f"{spec.cluster_id}: unsupported protocols {unknown}")
    if ces.protocols:
        protocol_nodes = spec.protocol_nodes()
        if not protocol_nodes:
            raise ContextError(f"{spec.cluster_id}: protocols require at least one protocol node")
        if ces.address_count != len(protocol_nodes):
            raise ContextError(
                f"{spec.cluster_id}: address_count ({ces.address_count}) must equal "
                f"protocol node count ({len(protocol_nodes)})"
            )
    if ces.addresses and len(ces.addresses) != ces.address_count:
        raise ContextError(f"{spec.cluster_id}: addresses length must equal address_count when set")


def _validate_replication(spec: ClusterSpec) -> None:
    """Replica 2 needs two failure groups and a secondary NSD server. No invented CLI flag."""
    if spec.filesystem.data_replicas == 1 and spec.filesystem.metadata_replicas == 1:
        return
    nsd_groups = {
        node.failure_group for node in spec.nodes if NodeRole.NSD in node.roles and node.volumes
    }
    if len(nsd_groups) < 2:
        raise ContextError(
            f"{spec.cluster_id}: replicas of 2 require NSD volumes in at least two failure groups"
        )
    build_nsds(spec)


def _validate_client(client: object) -> None:
    from framework.context.models import ClientSpec

    if not isinstance(client, ClientSpec):
        raise ContextError("client entry is not a ClientSpec")
    if client.infra != "ibm_cloud":
        raise ContextError(f"{client.client_id}: infra must be ibm_cloud")
    if client.count < 1:
        raise ContextError(f"{client.client_id}: count must be >= 1")
    unknown = [protocol for protocol in client.protocols if protocol not in PROTOCOLS]
    if unknown:
        raise ContextError(f"{client.client_id}: unsupported protocols {unknown}")
