"""Bucket policy coverage (plan S3-312 … S3-315)."""

from __future__ import annotations

import pytest

from framework.fixtures.s3_io import delete_object, get_object_bytes, put_object_bytes
from library.s3.client import delete_bucket_policy, get_bucket_policy, put_bucket_policy
from tests.s3._support import deny_all_policy, skip_if_unsupported

pytest.importorskip("botocore")
from botocore.exceptions import ClientError  # noqa: E402

pytestmark = [
    pytest.mark.auth,
    pytest.mark.security,
    pytest.mark.ces,
    pytest.mark.s3,
    pytest.mark.scale,
    pytest.mark.tier1,
]


def test_bucket_policy_put_get_delete(
    s3_client,
    s3_bucket_name: str,
) -> None:
    """S3-313…315: apply, read, and delete a bucket policy."""
    policy = deny_all_policy(s3_bucket_name)
    try:
        put_bucket_policy(s3_client, s3_bucket_name, policy)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="PutBucketPolicy")
    try:
        got = get_bucket_policy(s3_client, s3_bucket_name)
        assert "ZypperDenyAll" in got or "Deny" in got
    finally:
        try:
            delete_bucket_policy(s3_client, s3_bucket_name)
        except ClientError as exc:
            skip_if_unsupported(exc, feature="DeleteBucketPolicy")


def test_bucket_policy_deny_blocks_then_allow_after_delete(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-312: deny policy blocks GetObject; removing policy restores access."""
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"policy-probe")
    try:
        try:
            put_bucket_policy(s3_client, s3_bucket_name, deny_all_policy(s3_bucket_name))
        except ClientError as exc:
            skip_if_unsupported(exc, feature="PutBucketPolicy")
        try:
            with pytest.raises(ClientError):
                get_object_bytes(s3_client, s3_bucket_name, s3_object_key)
        finally:
            delete_bucket_policy(s3_client, s3_bucket_name)
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == b"policy-probe"
    finally:
        try:
            delete_bucket_policy(s3_client, s3_bucket_name)
        except ClientError:
            pass
        delete_object(s3_client, s3_bucket_name, s3_object_key)
