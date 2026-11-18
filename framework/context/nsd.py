"""NSD layout derived from node roles and nsd_access (not replica count alone)."""

from __future__ import annotations

from constants.defaults import NodeRole
from framework.context.errors import ContextError
from framework.context.models import ClusterSpec, NsdSpec


def build_nsds(spec: ClusterSpec) -> tuple[NsdSpec, ...]:
    """
    One NSD per data volume.

    ``nsd_access: local`` (IBM Cloud VPC / shared-nothing): primary only — each
    disk is attached to one VSI; other nodes reach it over the network via that
    NSD server. Filesystem replicas still protect data across failure groups.

    ``nsd_access: shared`` (SAN / dual-attach): primary + secondary in another
    failure group — both servers must see the same physical device.
    """
    nsd_nodes = [node for node in spec.nodes if NodeRole.NSD in node.roles]
    use_secondary = spec.filesystem.nsd_access == "shared"
    built: list[NsdSpec] = []
    for node in nsd_nodes:
        secondary = ""
        if use_secondary and node.volumes:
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
                    "failure group (required when filesystem.nsd_access is 'shared')"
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
