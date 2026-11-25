"""Bucket policy / CORS / ACL / lock smoke (never Deny ``s3:*`` on shared buckets).

Markers: ``auth``, ``security``, ``tier1``, ``ces``, ``s3``, ``scale``.
TC range: S3-TC-080 … S3-TC-086 — see ``docs/s3-test-cases/08-policy.md``.
Gated: AccessDenied / NotImplemented → ``pytest.skip`` via ``skip_if_unsupported``.
"""

from __future__ import annotations

import pytest

from framework.fixtures.s3_io import delete_object, get_object_bytes, put_object_bytes
from library.s3.client import (
    delete_bucket_cors,
    delete_bucket_policy,
    get_bucket_acl,
    get_bucket_cors,
    get_bucket_policy,
    get_object_acl,
    get_object_lock_configuration,
    put_bucket_cors,
    put_bucket_policy,
)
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


def test_bucket_policy_invalid_document_rejected(
    s3_client,
    s3_bucket_name: str,
) -> None:
    """S3-TC-082: Invalid bucket policy document is rejected.

    Objective: Malformed policy JSON/document does not apply.
    Prerequisites: Common live S3; PutBucketPolicy supported (else skip on first probe).
    Validates: PutBucketPolicy with garbage raises ClientError.
    Acceptance: Error raised; no sticky policy left behind.
    """
    step("Probe PutBucketPolicy support with valid deny, then delete")
    try:
        put_bucket_policy(s3_client, s3_bucket_name, deny_object_io_policy(s3_bucket_name))
    except ClientError as exc:
        skip_if_unsupported(exc, feature="PutBucketPolicy")
    try:
        delete_bucket_policy(s3_client, s3_bucket_name)
    except ClientError:
        pass
    step("Expect invalid policy document to fail")
    with pytest.raises(ClientError):
        put_bucket_policy(s3_client, s3_bucket_name, "{not-json")
    step("Cleanup: clear policy if anything stuck")
    try:
        delete_bucket_policy(s3_client, s3_bucket_name)
    except ClientError:
        pass


def test_bucket_policy_multi_statement_round_trip(
    s3_client,
    s3_bucket_name: str,
) -> None:
    """S3-TC-083: Multi-statement object-IO deny policy put/get/delete.

    Objective: Policy with two Deny statements is stored and removable.
    Prerequisites: Common live S3; PutBucketPolicy supported (else skip).
    Validates: GetBucketPolicy contains both Sids; delete clears policy.
    Acceptance: Never uses Deny on ``s3:*``.
    """
    policy = (
        "{"
        '"Version":"2012-10-17",'
        '"Statement":['
        "{"
        '"Sid":"ZypperDenyGet",'
        '"Effect":"Deny",'
        '"Principal":"*",'
        '"Action":["s3:GetObject"],'
        f'"Resource":["arn:aws:s3:::{s3_bucket_name}/*"]'
        "},"
        "{"
        '"Sid":"ZypperDenyPut",'
        '"Effect":"Deny",'
        '"Principal":"*",'
        '"Action":["s3:PutObject"],'
        f'"Resource":["arn:aws:s3:::{s3_bucket_name}/*"]'
        "}"
        "]}"
    )
    step("Put multi-statement object-IO deny policy")
    try:
        put_bucket_policy(s3_client, s3_bucket_name, policy)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="PutBucketPolicy")
    try:
        step("Confirm both statement Sids are present")
        got = get_bucket_policy(s3_client, s3_bucket_name)
        assert "ZypperDenyGet" in got
        assert "ZypperDenyPut" in got
        assert "s3:*" not in got
    finally:
        step("Cleanup: delete multi-statement policy")
        try:
            delete_bucket_policy(s3_client, s3_bucket_name)
        except ClientError:
            pass


def test_bucket_cors_put_get_delete(
    s3_client,
    s3_bucket_name: str,
) -> None:
    """S3-TC-084: Bucket CORS put/get/delete when supported.

    Objective: CORS configuration CRUD on the deploy bucket.
    Prerequisites: Common live S3; PutBucketCors allowed (else skip).
    Validates: GetBucketCors returns the rule Origin; delete succeeds.
    Acceptance: Asserts pass or skip if unsupported.
    """
    rules = [
        {
            "AllowedHeaders": ["*"],
            "AllowedMethods": ["GET", "PUT", "HEAD"],
            "AllowedOrigins": ["https://example.invalid"],
            "ExposeHeaders": ["ETag"],
            "MaxAgeSeconds": 60,
        }
    ]
    step("PutBucketCors")
    try:
        put_bucket_cors(s3_client, s3_bucket_name, rules)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="PutBucketCors")
    try:
        step("Confirm GetBucketCors includes AllowedOrigin")
        got = get_bucket_cors(s3_client, s3_bucket_name)
        assert got
        origins = []
        for rule in got:
            origins.extend(str(item) for item in (rule.get("AllowedOrigins") or []))
        assert "https://example.invalid" in origins
    finally:
        step("Cleanup: DeleteBucketCors")
        try:
            delete_bucket_cors(s3_client, s3_bucket_name)
        except ClientError:
            pass


def test_bucket_and_object_acl_get_smoke(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-085: GetBucketAcl / GetObjectAcl smoke when supported.

    Objective: ACL read APIs respond for owner bucket/object (NSFS may be limited).
    Prerequisites: Common live S3.
    Validates: Responses include Owner or Grants; unsupported → skip.
    Acceptance: Smoke assert or skip; object cleaned up.
    """
    step("GetBucketAcl")
    try:
        bucket_acl = get_bucket_acl(s3_client, s3_bucket_name)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="GetBucketAcl")
        raise
    assert bucket_acl.get("Owner") or bucket_acl.get("Grants")
    step("Put object and GetObjectAcl")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"acl-smoke")
    try:
        try:
            object_acl = get_object_acl(s3_client, s3_bucket_name, s3_object_key)
        except ClientError as exc:
            skip_if_unsupported(exc, feature="GetObjectAcl")
            raise
        assert object_acl.get("Owner") or object_acl.get("Grants")
    finally:
        step("Cleanup: delete ACL probe object")
        try:
            delete_object(s3_client, s3_bucket_name, s3_object_key)
        except ClientError:
            pass


def test_object_lock_configuration_get_smoke(
    s3_client,
    s3_bucket_name: str,
) -> None:
    """S3-TC-086: GetObjectLockConfiguration smoke (usually unsupported on NSFS).

    Objective: Probe Object Lock config API without mutating bucket lock state.
    Prerequisites: Common live S3.
    Validates: Call returns a dict **or** skips on AccessDenied/NotImplemented.
    Acceptance: Skip is success for CES builds without Object Lock.
    """
    step("GetObjectLockConfiguration (expect skip on most CES builds)")
    try:
        cfg = get_object_lock_configuration(s3_client, s3_bucket_name)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="GetObjectLockConfiguration")
        raise
    assert isinstance(cfg, dict)
