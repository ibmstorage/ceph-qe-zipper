"""P0 CES S3 bucket/object sanity (NooBaa on CES).

Markers: ``sanity``, ``ces``, ``s3``, ``scale``.
TC range: S3-TC-001 … S3-TC-006 — see ``docs/s3-test-cases.md``.
"""

from __future__ import annotations

import pytest

from framework.fixtures.s3_io import (
    copy_object,
    delete_object,
    delete_objects,
    get_object_bytes,
    head_bucket,
    head_object,
    list_buckets,
    list_objects,
    put_object_bytes,
    sha256_bytes,
)
from tests.s3._support import step

pytestmark = [pytest.mark.sanity, pytest.mark.ces, pytest.mark.s3, pytest.mark.scale]


def test_endpoint_lists_buckets(s3_client) -> None:
    """S3-TC-001: Endpoint lists buckets.

    Objective: Confirm the CES S3 endpoint accepts authenticated ListBuckets.
    Prerequisites: Common live S3 (deploy account keys; reachable CES IP).
    Validates: Return value is a Python list (empty or populated).
    Acceptance: No ClientError; isinstance(names, list).
    """
    step("List buckets on CES endpoint")
    names = list_buckets(s3_client)
    step("Confirm ListBuckets returns a list")
    assert isinstance(names, list)


def test_head_default_bucket(s3_client, s3_bucket_name: str) -> None:
    """S3-TC-002: Head and list the deploy-time bucket.

    Objective: Deploy bucket is present and headable.
    Prerequisites: Common live S3; ``s3_bucket_name`` from run.yaml.
    Validates: HeadBucket succeeds; bucket name appears in ListBuckets.
    Acceptance: Both checks pass (CreateBucket is out of scope).
    """
    step("Head deploy bucket %s", s3_bucket_name)
    head_bucket(s3_client, s3_bucket_name)
    step("Confirm bucket appears in ListBuckets")
    assert s3_bucket_name in list_buckets(s3_client)


def test_put_get_head_list_delete(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-003: Put / get / head / list / delete round-trip.

    Objective: Full object CRUD on the deploy bucket with a unique key.
    Prerequisites: Common live S3; writable bucket path (uid/gid ownership).
    Validates: GET body == PUT; Head ContentLength; key in List then absent after Delete.
    Acceptance: All asserts pass; finally best-effort deletes the key.
    """
    body = b"zypper-s3-sanity-" + s3_object_key.encode()
    step("Put object")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)
    try:
        step("Confirm GET, Head ContentLength, and list membership")
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == body
        meta = head_object(s3_client, s3_bucket_name, s3_object_key)
        assert int(meta["ContentLength"]) == len(body)
        assert s3_object_key in list_objects(s3_client, s3_bucket_name)
        step("Delete object and confirm absent from list")
        delete_object(s3_client, s3_bucket_name, s3_object_key)
        assert s3_object_key not in list_objects(s3_client, s3_bucket_name)
    finally:
        step("Cleanup: delete object")
        try:
            delete_object(s3_client, s3_bucket_name, s3_object_key)
        except Exception:  # noqa: BLE001 - best-effort cleanup
            pass


def test_copy_object(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    """S3-TC-004: In-bucket CopyObject preserves content.

    Objective: CopyObject duplicates object bytes under a new key.
    Prerequisites: Common live S3.
    Validates: GET(dest) == source body.
    Acceptance: Content match; source and dest deleted in finally.
    """
    body = b"copy-source"
    dest = f"{s3_object_key}-copy"
    step("Put source object and copy in-bucket")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)
    try:
        copy_object(s3_client, s3_bucket_name, s3_object_key, dest)
        step("Confirm GET of dest matches source body")
        assert get_object_bytes(s3_client, s3_bucket_name, dest) == body
    finally:
        step("Cleanup: delete source and dest")
        delete_objects(s3_client, s3_bucket_name, [s3_object_key, dest])


def test_multi_object_delete(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    """S3-TC-005: DeleteObjects clears multiple keys.

    Objective: Batch delete removes all listed keys.
    Prerequisites: Common live S3.
    Validates: List by prefix is empty after DeleteObjects.
    Acceptance: Prefix list == []; finally re-deletes if needed.
    """
    keys = [f"{s3_object_key}-{i}" for i in range(3)]
    try:
        step("Put 3 objects and DeleteObjects")
        for key in keys:
            put_object_bytes(s3_client, s3_bucket_name, key, b"x")
        delete_objects(s3_client, s3_bucket_name, keys)
        step("Confirm prefix list is empty")
        listed = list_objects(s3_client, s3_bucket_name, prefix=s3_object_key)
        assert listed == []
    finally:
        step("Cleanup: delete leftover keys")
        try:
            delete_objects(s3_client, s3_bucket_name, keys)
        except Exception:  # noqa: BLE001 - best-effort cleanup
            pass


def test_checksum_round_trip(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    """S3-TC-006: SHA-256 of body survives put/get.

    Objective: Content integrity beyond ETag-only checks.
    Prerequisites: Common live S3.
    Validates: sha256(GET) == sha256(PUT) for a patterned payload.
    Acceptance: Digests equal; object deleted in finally.
    """
    body = bytes(range(256)) * 4
    digest = sha256_bytes(body)
    step("Put patterned object")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)
    try:
        step("Confirm SHA-256 of GET matches put")
        assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, s3_object_key)) == digest
    finally:
        step("Cleanup: delete object")
        delete_object(s3_client, s3_bucket_name, s3_object_key)
