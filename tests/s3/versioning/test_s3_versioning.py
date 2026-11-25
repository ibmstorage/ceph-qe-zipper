"""Object versioning when supported by CES S3 (gated).

Markers: ``versioning``, ``tier1``, ``ces``, ``s3``, ``scale``.
TC range: S3-TC-110 … S3-TC-114 — see ``docs/s3-test-cases/11-versioning.md``.
AccessDenied / NotImplemented → skip.
"""

from __future__ import annotations

import pytest

from framework.fixtures.s3_io import copy_object, delete_object, get_object_bytes, put_object_bytes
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


def _enable_versioning(s3_client, bucket: str) -> None:
    try:
        put_bucket_versioning(s3_client, bucket, "Enabled")
    except ClientError as exc:
        skip_if_unsupported(exc, feature="PutBucketVersioning")


def _cleanup_versions(s3_client, bucket: str, key: str) -> None:
    try:
        listed = list_object_versions(s3_client, bucket, prefix=key)
    except ClientError:
        listed = {}
    for item in listed.get("Versions") or []:
        vid = item.get("VersionId")
        if not vid:
            continue
        try:
            delete_object(s3_client, bucket, key, version_id=str(vid))
        except ClientError:
            pass
    for item in listed.get("DeleteMarkers") or []:
        vid = item.get("VersionId")
        if not vid:
            continue
        try:
            delete_object(s3_client, bucket, key, version_id=str(vid))
        except ClientError:
            pass
    try:
        put_bucket_versioning(s3_client, bucket, "Suspended")
    except ClientError:
        pass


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
    _enable_versioning(s3_client, s3_bucket_name)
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
        step("Confirm each VersionId is unique and IsLatest marks one entry")
        ids = [str(item.get("VersionId") or "") for item in version_list]
        assert all(ids)
        assert len(set(ids)) == len(ids)
        assert any(bool(item.get("IsLatest")) for item in version_list)
    finally:
        step("Cleanup: delete all versions and suspend versioning")
        _cleanup_versions(s3_client, s3_bucket_name, s3_object_key)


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
    _enable_versioning(s3_client, s3_bucket_name)
    step("Suspend bucket versioning")
    put_bucket_versioning(s3_client, s3_bucket_name, "Suspended")
    step("Confirm versioning status is Suspended")
    status = get_bucket_versioning(s3_client, s3_bucket_name)
    assert str(status.get("Status") or "").lower() == "suspended"


def test_versioning_delete_marker_and_get_by_version_id(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-112: Delete marker hides current; Get by VersionId still returns body.

    Objective: DeleteObject without VersionId creates a delete marker; prior versions remain.
    Prerequisites: Common live S3; versioning enabled (else skip).
    Validates: Current GET fails after delete; GET with VersionId returns v2 body;
    ListObjectVersions includes DeleteMarkers.
    Acceptance: Asserts pass or skip if versioning unsupported; versions cleaned up.
    """
    step("Enable versioning and put v1/v2")
    _enable_versioning(s3_client, s3_bucket_name)
    try:
        put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"v1")
        put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"v2")
        listed = list_object_versions(s3_client, s3_bucket_name, prefix=s3_object_key)
        versions = listed.get("Versions") or []
        assert len(versions) >= 2
        latest = next(item for item in versions if item.get("IsLatest"))
        latest_id = str(latest.get("VersionId") or "")
        assert latest_id
        step("Delete current key (expect delete marker)")
        delete_object(s3_client, s3_bucket_name, s3_object_key)
        with pytest.raises(ClientError):
            get_object_bytes(s3_client, s3_bucket_name, s3_object_key)
        step("GET by VersionId still returns v2")
        assert (
            get_object_bytes(s3_client, s3_bucket_name, s3_object_key, version_id=latest_id)
            == b"v2"
        )
        after = list_object_versions(s3_client, s3_bucket_name, prefix=s3_object_key)
        assert after.get("DeleteMarkers")
    finally:
        step("Cleanup versions")
        _cleanup_versions(s3_client, s3_bucket_name, s3_object_key)


def test_versioning_copy_object(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-113: CopyObject under versioning preserves source body on dest.

    Objective: In-bucket copy of a versioned object yields readable dest content.
    Prerequisites: Common live S3; versioning enabled (else skip).
    Validates: GET(dest) == source body.
    Acceptance: Content match; versions cleaned up.
    """
    dest = f"{s3_object_key}-copy"
    step("Enable versioning, put source, copy to dest")
    _enable_versioning(s3_client, s3_bucket_name)
    try:
        put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"ver-copy")
        copy_object(s3_client, s3_bucket_name, s3_object_key, dest)
        step("Confirm dest GET matches source")
        assert get_object_bytes(s3_client, s3_bucket_name, dest) == b"ver-copy"
    finally:
        step("Cleanup source and dest versions")
        _cleanup_versions(s3_client, s3_bucket_name, s3_object_key)
        _cleanup_versions(s3_client, s3_bucket_name, dest)


def test_versioning_suspend_then_reupload(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-114: After suspend, overwrite is readable as current object.

    Objective: Suspended versioning still allows put/get of the current object.
    Prerequisites: Common live S3; versioning APIs allowed (else skip).
    Validates: GET after suspend+put returns the new body.
    Acceptance: Body match; cleanup versions/suspend.
    """
    step("Enable, put v1, suspend, put after-suspend body")
    _enable_versioning(s3_client, s3_bucket_name)
    try:
        put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"before-suspend")
        put_bucket_versioning(s3_client, s3_bucket_name, "Suspended")
        put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"after-suspend")
        step("Confirm current GET is after-suspend body")
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == b"after-suspend"
    finally:
        step("Cleanup versions")
        _cleanup_versions(s3_client, s3_bucket_name, s3_object_key)
