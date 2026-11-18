"""Tear down tagged IBM Cloud resources."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from constants.defaults import TEARDOWN_DELETE_ATTEMPTS, TEARDOWN_DELETE_DELAY, TIMEOUT_VSI_DELETED
from library.ibmcloud.provider import CloudProvider

logger = logging.getLogger(__name__)


def teardown_infra(env_name: str, provider: CloudProvider) -> None:
    """
    Delete instances, wait until they are gone, then volumes and reserved IPs.

    Volumes and primary reserved IPs stay attached until instance delete finishes;
    a short sleep is not enough (409 still attached / in use).
    """
    resources = provider.list_by_tag(env_name)
    instance_ids = list(resources.get("instances") or [])
    volume_ids = list(resources.get("volumes") or [])
    reserved_ip_ids = list(resources.get("reserved_ips") or [])

    for instance_id in instance_ids:
        logger.info("Deleting instance %s", instance_id)
        provider.delete_instance(instance_id)

    if instance_ids:
        logger.info(
            "Waiting for %s instance(s) to finish deleting (timeout=%ss)",
            len(instance_ids),
            TIMEOUT_VSI_DELETED,
        )
        provider.wait_instances_deleted(instance_ids, timeout=TIMEOUT_VSI_DELETED)

    _delete_with_retries(
        volume_ids,
        provider.delete_volume,
        kind="volume",
    )
    _delete_with_retries(
        reserved_ip_ids,
        provider.delete_reserved_ip,
        kind="reserved IP",
    )

    leftovers = provider.list_by_tag(env_name)
    remaining = {kind: ids for kind, ids in leftovers.items() if ids}
    if remaining:
        detail = ", ".join(f"{kind}={len(ids)}" for kind, ids in remaining.items())
        raise RuntimeError(
            f"Teardown incomplete for env={env_name}: leftover {detail}. "
            "Re-run teardown after IBM Cloud finishes releasing attachments."
        )
    logger.info("Teardown complete for env=%s (no leftover prefix resources)", env_name)


def _delete_with_retries(
    resource_ids: list[str],
    delete_fn: Callable[[str], None],
    *,
    kind: str,
    attempts: int = TEARDOWN_DELETE_ATTEMPTS,
    delay_seconds: float = TEARDOWN_DELETE_DELAY,
) -> None:
    pending = [item for item in resource_ids if item]
    if not pending:
        return
    for attempt in range(1, attempts + 1):
        failed: list[tuple[str, str]] = []
        for resource_id in pending:
            logger.info(
                "Deleting %s %s (attempt %s/%s)",
                kind,
                resource_id,
                attempt,
                attempts,
            )
            try:
                delete_fn(resource_id)
            except Exception as exc:  # noqa: BLE001 — collect and retry 409s
                failed.append((resource_id, str(exc)))
                logger.warning("delete %s %s failed: %s", kind, resource_id, exc)
        if not failed:
            return
        pending = [resource_id for resource_id, _ in failed]
        if attempt < attempts:
            logger.info(
                "%s %s(s) still busy; retrying in %ss",
                len(pending),
                kind,
                delay_seconds,
            )
            time.sleep(delay_seconds)
    raise RuntimeError(
        f"Failed to delete {len(pending)} {kind}(s) after {attempts} attempts: "
        + ", ".join(pending)
    )
