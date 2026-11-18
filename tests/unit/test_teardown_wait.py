"""Teardown waits for instance delete before volumes/RIPs."""

from __future__ import annotations

import pytest

from library.ibmcloud.fake import FakeCloudProvider
from workflows.infra.ibm_cloud.teardown import teardown_infra


def test_teardown_waits_then_clears_prefix_resources() -> None:
    cloud = FakeCloudProvider()
    rip_id, _ = cloud.create_reserved_ip("tear-scale-1-n1-ip")
    cloud.create_vsi(
        name="tear-scale-1-n1",
        profile="bx2-2x8",
        image_id="image-1",
        zone="eu-de-1",
        reserved_ip_id=rip_id,
        volume_count=1,
        volume_capacity_gb=10,
        tags={"node-id": "n1", "zypper-role": "scale"},
    )
    ces_id, _ = cloud.create_reserved_ip("tear-scale-1-ces-0")
    assert cloud.list_by_tag("tear")["instances"]
    teardown_infra("tear", cloud)
    leftovers = cloud.list_by_tag("tear")
    assert leftovers["instances"] == []
    assert leftovers["volumes"] == []
    assert leftovers["reserved_ips"] == []
    assert ces_id not in cloud.reserved_ips


def test_teardown_raises_if_instance_never_goes_away() -> None:
    cloud = FakeCloudProvider()
    rip_id, _ = cloud.create_reserved_ip("stuck-scale-1-n1-ip")
    node = cloud.create_vsi(
        name="stuck-scale-1-n1",
        profile="bx2-2x8",
        image_id="image-1",
        zone="eu-de-1",
        reserved_ip_id=rip_id,
        volume_count=0,
        volume_capacity_gb=0,
        tags={"node-id": "n1", "zypper-role": "scale"},
    )

    def _noop_delete(_instance_id: str) -> None:
        return

    cloud.delete_instance = _noop_delete  # type: ignore[method-assign]
    with pytest.raises(TimeoutError, match="not deleted"):
        teardown_infra("stuck", cloud)
    assert node.instance_id in cloud.instances
