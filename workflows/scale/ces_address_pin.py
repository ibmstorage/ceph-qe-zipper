"""Pin CES pool IPs to protocol nodes to match static VPC secondary binds."""

from __future__ import annotations

import logging
import re

from framework.context.models import ClusterSpec
from helpers.ssh import CommandRunner
from library.scale.mm import MmCes
from library.scale.paths import resolve_mm_binary

logger = logging.getLogger(__name__)

# IPv4 token at start of an mmces address list data line.
_ADDR_LINE = re.compile(
    r"^\s*(?P<ip>(?:\d{1,3}\.){3}\d{1,3})\s+(?P<node>\S+)",
)


def parse_ces_address_owners(address_list_output: str) -> dict[str, str]:
    """Map CES IP → owning node name from ``mmces address list`` text."""
    owners: dict[str, str] = {}
    for line in address_list_output.splitlines():
        stripped = line.strip()
        if not stripped or stripped.lower().startswith("address"):
            continue
        if set(stripped) <= {"-", " "}:
            continue
        match = _ADDR_LINE.match(stripped)
        if not match:
            continue
        owners[match.group("ip")] = match.group("node")
    return owners


def pin_ces_addresses_to_vpc_layout(
    spec: ClusterSpec,
    runner: CommandRunner,
    host: str,
) -> None:
    """
    Move each CES IP onto ``protocol_nodes[i]`` (same order as VPC secondary bind)
    and set ``mmces address policy node-affinity`` so toolkit rebalance does not
    freely reshuffle away from the static cloud map.
    """
    protocol_nodes = spec.protocol_nodes()
    addresses = list(spec.ces.addresses)
    if not protocol_nodes or not addresses:
        logger.info("No CES protocol nodes/addresses; skipping CES address pin")
        return
    if len(addresses) != len(protocol_nodes):
        raise RuntimeError(
            f"{spec.cluster_id}: cannot pin CES addresses; "
            f"{len(addresses)} addresses vs {len(protocol_nodes)} protocol nodes"
        )

    desired = {address: protocol_nodes[index].name for index, address in enumerate(addresses)}
    mmces_bin = resolve_mm_binary(runner, host, "mmces")
    ces = MmCes(runner, host, binary=mmces_bin)

    listed = ces.address_list()
    owners = parse_ces_address_owners(listed)
    logger.info("CES address owners before pin: %s", owners or "(none parsed)")

    for address, node_name in desired.items():
        current = owners.get(address, "")
        if current == node_name:
            logger.info("CES IP %s already on %s; leaving in place", address, node_name)
            continue
        logger.info(
            "Pinning CES IP %s → %s (was %s) to match VPC secondary bind",
            address,
            node_name,
            current or "unknown",
        )
        ces.address_move(address, ces_node=node_name)

    logger.info("Setting mmces address policy node-affinity for lab VPC static binds")
    ces.address_policy("node-affinity")

    listed = ces.address_list()
    owners = parse_ces_address_owners(listed)
    logger.info("CES address owners after pin: %s", owners)
    mismatched = [
        f"{ip} on {owners.get(ip, '?')} (want {node})"
        for ip, node in desired.items()
        if owners.get(ip) != node
    ]
    if mismatched:
        raise RuntimeError(
            "CES address pin did not match VPC layout after move: "
            + "; ".join(mismatched)
            + f"\nmmces address list:\n{listed}"
        )
