"""Object versioning coverage (plan S3-701 …) when supported by CES S3."""

from __future__ import annotations

import pytest

from framework.fixtures.s3_io import delete_object, get_object_bytes, put_object_bytes
from library.s3.client import get_bucket_versioning, list_object_versions, put_bucket_versioning
from tests.s3._support import skip_if_unsupported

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
    """Enable versioning, upload two versions, list both, read current."""
    try:
        put_bucket_versioning(s3_client, s3_bucket_name, "Enabled")
    except ClientError as exc:
        skip_if_unsupported(exc, feature="PutBucketVersioning")
    try:
        status = get_bucket_versioning(s3_client, s3_bucket_name)
        assert str(status.get("Status") or "").lower() == "enabled"
        put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"v1")
        put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"v2")
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == b"v2"
        versions = list_object_versions(s3_client, s3_bucket_name, prefix=s3_object_key)
        version_list = versions.get("Versions") or []
        assert len(version_list) >= 2
    finally:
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
    """Suspend versioning after enable (when API is available)."""
    try:
        put_bucket_versioning(s3_client, s3_bucket_name, "Enabled")
    except ClientError as exc:
        skip_if_unsupported(exc, feature="PutBucketVersioning")
    put_bucket_versioning(s3_client, s3_bucket_name, "Suspended")
    status = get_bucket_versioning(s3_client, s3_bucket_name)
    assert str(status.get("Status") or "").lower() == "suspended"
