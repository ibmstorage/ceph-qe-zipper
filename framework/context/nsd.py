"""NSD layout derived from node roles and replica settings."""

from __future__ import annotations

from constants.defaults import NodeRole
from framework.context.errors import ContextError
from framework.context.models import ClusterSpec, NsdSpec


def build_nsds(spec: ClusterSpec) -> tuple[NsdSpec, ...]:
    """One NSD per data volume. Replica 2 pairs a secondary in another failure group."""
    nsd_nodes = [node for node in spec.nodes if NodeRole.NSD in node.roles]
    need_secondary = spec.filesystem.data_replicas > 1 or spec.filesystem.metadata_replicas > 1
    built: list[NsdSpec] = []
    for node in nsd_nodes:
        secondary = ""
        if need_secondary and node.volumes:
            partner = next(
                (
                    other
                    for other in nsd_nodes
                    if other.id != node.id and other.failure_group != node.failure_group
                ),
                None,
            )
            if partner is None:
                raise ContextError(
                    f"{spec.cluster_id}: node {node.id} has no NSD partner in another "
                    "failure group, required when replicas are 2"
                )
            secondary = partner.name
        for volume in node.volumes:
            built.append(
                NsdSpec(
                    device=volume.device,
                    primary=node.name,
                    secondary=secondary,
                    failure_group=node.failure_group,
                    filesystem=spec.filesystem.name,
                )
            )
    return tuple(built)
