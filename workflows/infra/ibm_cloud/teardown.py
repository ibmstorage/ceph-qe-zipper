"""Tear down tagged IBM Cloud resources."""

from __future__ import annotations

import logging
import time

from library.ibmcloud.provider import CloudProvider

logger = logging.getLogger(__name__)


def teardown_infra(env_name: str, provider: CloudProvider) -> None:
    """Delete instances first, then reserved IPs and leftover volumes."""
    resources = provider.list_by_tag(env_name)
    for instance_id in resources.get("instances", []):
        logger.info("Deleting instance %s", instance_id)
        provider.delete_instance(instance_id)
    time.sleep(5)
    for volume_id in resources.get("volumes", []):
        logger.info("Deleting volume %s", volume_id)
        provider.delete_volume(volume_id)
    for reserved_ip_id in resources.get("reserved_ips", []):
        logger.info("Deleting reserved IP %s", reserved_ip_id)
        provider.delete_reserved_ip(reserved_ip_id)
