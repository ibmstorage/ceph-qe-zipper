"""Object versioning when supported by CES S3 (gated).

Markers: ``versioning``, ``tier1``, ``ces``, ``s3``, ``scale``.
TC range: S3-TC-110 … S3-TC-111 — see ``docs/s3-test-cases.md``.
AccessDenied / NotImplemented → skip.
"""

from __future__ import annotations

import pytest

from framework.fixtures.s3_io import delete_object, get_object_bytes, put_object_bytes
from library.s3.client import get_bucket_versioning, list_object_versions, put_bucket_versioning
from tests.s3._support import skip_if_unsupported, step

pytest.importorskip("botocore")
from botocore.exceptions import ClientError  # noqa: E402

pytestmark = [
    pytest.mark.versioning,
    pytest.mark.ces,
    pytest.mark.s3,
    pytest.mark.scale,
    pytest.mark.tier1,
]


def test_enable_versioning_and_list_versions(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-110: Enable versioning, two PUTs, list versions, read current.

    Objective: When supported, versioning retains multiple versions of a key.
    Prerequisites: Common live S3; PutBucketVersioning allowed (else skip).
    Validates: Status Enabled; current GET == v2; ListObjectVersions has >= 2 entries.
    Acceptance: Asserts pass or skip if AccessDenied/unsupported; best-effort suspend/cleanup.
    """
    step("Enable bucket versioning")
    try:
        put_bucket_versioning(s3_client, s3_bucket_name, "Enabled")
    except ClientError as exc:
        skip_if_unsupported(exc, feature="PutBucketVersioning")
    try:
        step("Confirm status Enabled and put v1 then v2")
        status = get_bucket_versioning(s3_client, s3_bucket_name)
        assert str(status.get("Status") or "").lower() == "enabled"
        put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"v1")
        put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"v2")
        step("Confirm current GET is v2 and at least two versions exist")
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == b"v2"
        versions = list_object_versions(s3_client, s3_bucket_name, prefix=s3_object_key)
        version_list = versions.get("Versions") or []
        assert len(version_list) >= 2
    finally:
        step("Cleanup: delete object and suspend versioning")
        try:
            # Best-effort cleanup of current version; older versions may remain.
            delete_object(s3_client, s3_bucket_name, s3_object_key)
        except ClientError:
            pass
        try:
            put_bucket_versioning(s3_client, s3_bucket_name, "Suspended")
        except ClientError:
            pass


def test_suspend_versioning(
    s3_client,
    s3_bucket_name: str,
) -> None:
    """S3-TC-111: Suspend versioning after enable.

    Objective: Bucket versioning status can move Enabled → Suspended.
    Prerequisites: Common live S3; PutBucketVersioning allowed (else skip).
    Validates: GetBucketVersioning Status == Suspended.
    Acceptance: Status assert or skip if enable unsupported.
    """
    step("Enable bucket versioning")
    try:
        put_bucket_versioning(s3_client, s3_bucket_name, "Enabled")
    except ClientError as exc:
        skip_if_unsupported(exc, feature="PutBucketVersioning")
    step("Suspend bucket versioning")
    put_bucket_versioning(s3_client, s3_bucket_name, "Suspended")
    step("Confirm versioning status is Suspended")
    status = get_bucket_versioning(s3_client, s3_bucket_name)
    assert str(status.get("Status") or "").lower() == "suspended"
