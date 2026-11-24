"""Bucket policy coverage (object-IO deny; never Deny ``s3:*`` on shared buckets).

Markers: ``auth``, ``security``, ``tier1``, ``ces``, ``s3``, ``scale``.
TC range: S3-TC-080 … S3-TC-081 — see ``docs/s3-test-cases.md``.
Gated: AccessDenied / NotImplemented → ``pytest.skip`` via ``skip_if_unsupported``.
"""

from __future__ import annotations

import pytest

from framework.fixtures.s3_io import delete_object, get_object_bytes, put_object_bytes
from library.s3.client import delete_bucket_policy, get_bucket_policy, put_bucket_policy
from tests.s3._support import deny_object_io_policy, skip_if_unsupported, step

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


@pytest.fixture(autouse=True)
def _clear_stale_bucket_policy(s3_client, s3_bucket_name: str) -> None:
    """Best-effort clear if a prior Deny-all left the shared bucket locked."""
    step("Clear stale bucket policy if present")
    try:
        delete_bucket_policy(s3_client, s3_bucket_name)
    except ClientError:
        pass


def test_bucket_policy_put_get_delete(
    s3_client,
    s3_bucket_name: str,
) -> None:
    """S3-TC-080: Put / get / delete bucket policy (object-IO deny only).

    Objective: Bucket policy CRUD works without locking admin APIs.
    Prerequisites: Common live S3; PutBucketPolicy supported (else skip).
    Validates: GetBucketPolicy contains ``ZypperDenyObjectIO`` or ``Deny``; delete succeeds.
    Acceptance: Policy applied and removed; never Deny ``s3:*`` on the shared lab bucket.
    """
    policy = deny_object_io_policy(s3_bucket_name)
    step("Put object-IO deny bucket policy")
    try:
        put_bucket_policy(s3_client, s3_bucket_name, policy)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="PutBucketPolicy")
    try:
        step("Confirm GetBucketPolicy contains deny statement")
        got = get_bucket_policy(s3_client, s3_bucket_name)
        assert "ZypperDenyObjectIO" in got or "Deny" in got
    finally:
        step("Cleanup: delete bucket policy")
        try:
            delete_bucket_policy(s3_client, s3_bucket_name)
        except ClientError as exc:
            skip_if_unsupported(exc, feature="DeleteBucketPolicy")


def test_bucket_policy_deny_blocks_then_allow_after_delete(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-081: Object Deny blocks GetObject; delete restores access.

    Objective: Narrow Deny on Get/Put/DeleteObject is enforced then reversible.
    Prerequisites: Common live S3; PutBucketPolicy supported (else skip).
    Validates: GET raises ClientError under Deny; after DeleteBucketPolicy GET == probe body.
    Acceptance: Deny effective; access restored; policy and object cleaned up.
    """
    step("Put probe object")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"policy-probe")
    try:
        step("Put deny policy and expect GetObject to fail")
        try:
            put_bucket_policy(s3_client, s3_bucket_name, deny_object_io_policy(s3_bucket_name))
        except ClientError as exc:
            skip_if_unsupported(exc, feature="PutBucketPolicy")
        try:
            with pytest.raises(ClientError):
                get_object_bytes(s3_client, s3_bucket_name, s3_object_key)
        finally:
            step("Delete policy and confirm GET matches probe body")
            delete_bucket_policy(s3_client, s3_bucket_name)
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == b"policy-probe"
    finally:
        step("Cleanup: delete policy and probe object")
        try:
            delete_bucket_policy(s3_client, s3_bucket_name)
        except ClientError:
            pass
        try:
            delete_object(s3_client, s3_bucket_name, s3_object_key)
        except ClientError:
            pass
