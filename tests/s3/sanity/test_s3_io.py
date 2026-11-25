"""P0 CES S3 bucket/object sanity (NooBaa on CES).

Markers: ``sanity``, ``ces``, ``s3``, ``scale``.
TC range: S3-TC-001 … S3-TC-009, S3-TC-015 … S3-TC-019, S3-TC-023 … S3-TC-025 — see ``docs/s3-test-cases/01-sanity.md``.
"""

from __future__ import annotations

import uuid

import pytest

from framework.fixtures.s3_io import (
    copy_object,
    create_bucket,
    delete_bucket,
    delete_object,
    delete_objects,
    get_object_bytes,
    head_bucket,
    head_object,
    list_buckets,
    list_objects,
    list_objects_delimited,
    put_object_bytes,
    sha256_bytes,
)
from library.s3.client import delete_object_tagging, get_object_tagging, put_object_tagging
from tests.s3._support import client_error_code, skip_if_unsupported, step

pytest.importorskip("botocore")
from botocore.exceptions import ClientError, ParamValidationError  # noqa: E402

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


def test_get_object_byte_range(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-007: GetObject Range returns the requested slice.

    Objective: HTTP Range on GetObject returns exact bytes (CES S3 / NooBaa).
    Prerequisites: Common live S3; writable deploy bucket.
    Validates: ``bytes=0-3`` and mid-slice match; invalid range raises ClientError.
    Acceptance: Slice asserts pass; invalid range fails; object deleted in finally.
    """
    body = b"0123456789abcdef"
    step("Put object for range GET (%s bytes)", len(body))
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)
    try:
        step("GET bytes=0-3 and confirm prefix slice")
        try:
            head = get_object_bytes(
                s3_client, s3_bucket_name, s3_object_key, byte_range="bytes=0-3"
            )
        except ClientError as exc:
            skip_if_unsupported(exc, feature="GetObject Range")
            raise
        assert head == body[0:4]
        step("GET bytes=4-9 and confirm mid slice")
        assert (
            get_object_bytes(s3_client, s3_bucket_name, s3_object_key, byte_range="bytes=4-9")
            == body[4:10]
        )
        step("Expect out-of-range Range to raise ClientError")
        with pytest.raises(ClientError):
            get_object_bytes(
                s3_client,
                s3_bucket_name,
                s3_object_key,
                byte_range="bytes=100-200",
            )
    finally:
        step("Cleanup: delete ranged object")
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_list_objects_prefix_and_delimiter(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-008: ListObjectsV2 prefix and delimiter group keys.

    Objective: Prefix filters keys; delimiter exposes CommonPrefixes (pseudo-dirs).
    Prerequisites: Common live S3; writable deploy bucket.
    Validates: Prefix list is exact set; delimited list returns root file + common prefix.
    Acceptance: Asserts pass; all keys deleted in finally.
    """
    root = f"{s3_object_key}/root.txt"
    nested_a = f"{s3_object_key}/dir-a/one.txt"
    nested_b = f"{s3_object_key}/dir-a/two.txt"
    other = f"{s3_object_key}/dir-b/x.txt"
    keys = [root, nested_a, nested_b, other]
    try:
        step("Put nested object tree under prefix %s", s3_object_key)
        for key, body in (
            (root, b"root"),
            (nested_a, b"a1"),
            (nested_b, b"a2"),
            (other, b"b"),
        ):
            put_object_bytes(s3_client, s3_bucket_name, key, body)

        step("List by prefix and confirm all four keys")
        listed = list_objects(s3_client, s3_bucket_name, prefix=f"{s3_object_key}/")
        assert set(listed) == set(keys)

        step("List with delimiter=/ and confirm CommonPrefixes")
        contents, prefixes = list_objects_delimited(
            s3_client,
            s3_bucket_name,
            prefix=f"{s3_object_key}/",
            delimiter="/",
        )
        assert root in contents
        assert nested_a not in contents
        assert f"{s3_object_key}/dir-a/" in prefixes
        assert f"{s3_object_key}/dir-b/" in prefixes
    finally:
        step("Cleanup: delete listing tree")
        delete_objects(s3_client, s3_bucket_name, keys)


def test_bucket_name_validation(s3_client) -> None:
    """S3-TC-009: CreateBucket accepts a valid name and rejects invalid names.

    Objective: DNS-style bucket naming rules enforced on CES S3 CreateBucket.
    Prerequisites: Common live S3; account may create buckets (newBucketsPath).
    Validates: Valid ephemeral bucket creates then deletes; invalid names raise.
    Acceptance: Valid path works; each invalid name fails (client or service);
    CreateBucket NotImplemented → skip.
    """
    valid = f"zyp-bkt-{uuid.uuid4().hex[:10]}"
    step("CreateBucket valid name %s", valid)
    try:
        create_bucket(s3_client, valid)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="CreateBucket")
        raise
    try:
        step("DeleteBucket %s after successful create", valid)
        delete_bucket(s3_client, valid)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="DeleteBucket")
        raise

    invalid_names = [
        "ab",  # too short
        "A" * 64,  # too long / uppercase
        "bad_bucket",  # underscore
        "BadName",  # uppercase
        ".starts-with-dot",
        "ends-with-dash-",
        "has..doubledot",
    ]
    for name in invalid_names:
        step("Expect CreateBucket to reject invalid name %r", name)
        try:
            create_bucket(s3_client, name)
        except (ClientError, ParamValidationError, ValueError):
            continue
        try:
            delete_bucket(s3_client, name)
        except ClientError:
            pass
        raise AssertionError(f"CreateBucket unexpectedly accepted invalid name {name!r}")


def test_object_key_name_validation(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-015: Safe and special object keys put/get/delete successfully.

    Objective: CES S3 accepts common AWS-safe key shapes under a unique prefix.
    Prerequisites: Common live S3; writable deploy bucket.
    Validates: PUT/GET body match for each key; empty key rejected.
    Acceptance: All safe keys round-trip; empty key raises; keys deleted in finally.
    """
    prefix = s3_object_key.rstrip("/")
    candidates = [
        f"{prefix}/plain.txt",
        f"{prefix}/with space.txt",
        f"{prefix}/plus+plus.txt",
        f"{prefix}/dot.dot.txt",
        f"{prefix}/under_score",
        f"{prefix}/uni-café",
        f"{prefix}/{'a' * 200}",
    ]
    written: list[str] = []
    try:
        for key in candidates:
            body = f"body:{key}".encode()
            step("Put/Get object key %r", key)
            put_object_bytes(s3_client, s3_bucket_name, key, body)
            written.append(key)
            assert get_object_bytes(s3_client, s3_bucket_name, key) == body

        step("Expect empty object key to be rejected")
        with pytest.raises((ClientError, ParamValidationError, ValueError)):
            put_object_bytes(s3_client, s3_bucket_name, "", b"nope")
    finally:
        step("Cleanup: delete naming keys")
        for key in written:
            try:
                delete_object(s3_client, s3_bucket_name, key)
            except ClientError:
                pass


def test_conditional_delete_if_match(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-016: DeleteObject IfMatch precondition when supported.

    Objective: Wrong ETag IfMatch fails; matching ETag deletes the object.
    Prerequisites: Common live S3; DeleteObject IfMatch supported (else skip).
    Validates: Bad IfMatch raises ClientError; good IfMatch removes the key.
    Acceptance: Asserts pass or skip if precondition deletes unsupported.
    """
    body = b"cond-delete"
    step("Put object and Head for ETag")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)
    try:
        meta = head_object(s3_client, s3_bucket_name, s3_object_key)
        etag = str(meta.get("ETag") or "").strip('"')
        assert etag
        step("Expect DeleteObject with wrong IfMatch to fail")
        try:
            delete_object(
                s3_client,
                s3_bucket_name,
                s3_object_key,
                if_match="00000000000000000000000000000000",
            )
        except ClientError as exc:
            code = client_error_code(exc)
            if code in {
                "NotImplemented",
                "MethodNotAllowed",
                "NotSupported",
                "AccessDenied",
            }:
                skip_if_unsupported(exc, feature="DeleteObject IfMatch")
            # PreconditionFailed / InvalidRequest / similar → expected.
        else:
            pytest.skip("DeleteObject IfMatch not enforced on this CES S3 release")
        step("DeleteObject with matching IfMatch")
        try:
            delete_object(s3_client, s3_bucket_name, s3_object_key, if_match=etag)
        except ClientError as exc:
            skip_if_unsupported(exc, feature="DeleteObject IfMatch")
            raise
        step("Confirm object is gone")
        with pytest.raises(ClientError):
            get_object_bytes(s3_client, s3_bucket_name, s3_object_key)
    finally:
        step("Cleanup: delete conditional object if present")
        try:
            delete_object(s3_client, s3_bucket_name, s3_object_key)
        except ClientError:
            pass


def test_put_get_user_metadata(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-017: User metadata survives PutObject / HeadObject.

    Objective: ``Metadata`` on Put is returned by Head (x-amz-meta-*).
    Prerequisites: Common live S3.
    Validates: Head Metadata contains the put keys/values (case-insensitive keys).
    Acceptance: Metadata match; object deleted in finally.
    """
    body = b"meta-body"
    meta = {"color": "blue", "owner": "zypper"}
    step("Put object with user Metadata")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body, Metadata=meta)
    try:
        step("Confirm HeadObject Metadata")
        headed = head_object(s3_client, s3_bucket_name, s3_object_key)
        got = {str(k).lower(): str(v) for k, v in (headed.get("Metadata") or {}).items()}
        assert got.get("color") == "blue"
        assert got.get("owner") == "zypper"
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == body
    finally:
        step("Cleanup: delete metadata object")
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_put_get_content_type(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-018: ContentType is stored and returned on Head/Get.

    Objective: PutObject ContentType round-trips via HeadObject.
    Prerequisites: Common live S3.
    Validates: Head ContentType starts with ``text/plain``.
    Acceptance: Content-Type assert; object deleted.
    """
    body = b"hello-content-type"
    step("Put object with ContentType=text/plain")
    put_object_bytes(
        s3_client,
        s3_bucket_name,
        s3_object_key,
        body,
        ContentType="text/plain",
    )
    try:
        step("Confirm Head ContentType")
        headed = head_object(s3_client, s3_bucket_name, s3_object_key)
        ctype = str(headed.get("ContentType") or "")
        assert ctype.startswith("text/plain"), ctype
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == body
    finally:
        step("Cleanup: delete content-type object")
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_object_tagging_put_get_delete(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-019: Object tagging put/get/delete when supported.

    Objective: TagSet round-trips on an object; delete clears tags.
    Prerequisites: Common live S3; object tagging APIs allowed (else skip).
    Validates: GetObjectTagging matches; after delete tags empty or absent.
    Acceptance: Asserts pass or skip if tagging unsupported.
    """
    step("Put object then PutObjectTagging")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"tagged")
    try:
        try:
            put_object_tagging(
                s3_client,
                s3_bucket_name,
                s3_object_key,
                {"env": "lab", "suite": "sanity"},
            )
        except ClientError as exc:
            skip_if_unsupported(exc, feature="PutObjectTagging")
            raise
        step("Confirm GetObjectTagging")
        tags = get_object_tagging(s3_client, s3_bucket_name, s3_object_key)
        assert tags.get("env") == "lab"
        assert tags.get("suite") == "sanity"
        step("DeleteObjectTagging and confirm empty")
        delete_object_tagging(s3_client, s3_bucket_name, s3_object_key)
        after = get_object_tagging(s3_client, s3_bucket_name, s3_object_key)
        assert after == {}
    finally:
        step("Cleanup: delete tagged object")
        try:
            delete_object_tagging(s3_client, s3_bucket_name, s3_object_key)
        except ClientError:
            pass
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_get_and_head_missing_object(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-023: Get/Head of a missing key raises ClientError.

    Objective: Missing object is a hard error, not an empty body.
    Prerequisites: Common live S3; key must not exist.
    Validates: GetObject and HeadObject raise ClientError (NoSuchKey/404).
    Acceptance: Both raises; no leftover object.
    """
    missing = f"{s3_object_key}-does-not-exist"
    step("Expect GetObject missing key to fail")
    with pytest.raises(ClientError):
        get_object_bytes(s3_client, s3_bucket_name, missing)
    step("Expect HeadObject missing key to fail")
    with pytest.raises(ClientError):
        head_object(s3_client, s3_bucket_name, missing)


def test_put_get_multiple_object_sizes(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-024: Put/Get integrity across several object sizes.

    Objective: 1 B, 1 KiB, 64 KiB, and 1 MiB bodies round-trip with SHA-256.
    Prerequisites: Common live S3.
    Validates: For each size, sha256(GET) == sha256(PUT) and ContentLength matches.
    Acceptance: All sizes pass; keys deleted in finally.
    """
    sizes = (1, 1024, 64 * 1024, 1024 * 1024)
    keys: list[str] = []
    try:
        for size in sizes:
            key = f"{s3_object_key}-{size}"
            body = bytes((i * 17) % 256 for i in range(size)) if size > 1 else b"x"
            step("Put/Get size=%s key=%s", size, key)
            put_object_bytes(s3_client, s3_bucket_name, key, body)
            keys.append(key)
            got = get_object_bytes(s3_client, s3_bucket_name, key)
            assert sha256_bytes(got) == sha256_bytes(body)
            meta = head_object(s3_client, s3_bucket_name, key)
            assert int(meta["ContentLength"]) == size
    finally:
        step("Cleanup: delete sized objects")
        if keys:
            delete_objects(s3_client, s3_bucket_name, keys)


def test_list_objects_respects_max_keys(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-025: ListObjectsV2 MaxKeys limits the page size.

    Objective: With 5 keys under a prefix, MaxKeys=2 returns at most 2 keys.
    Prerequisites: Common live S3.
    Validates: len(list) <= 2; full prefix list has 5 keys.
    Acceptance: Pagination bound holds; keys deleted.
    """
    keys = [f"{s3_object_key}/n{i}" for i in range(5)]
    try:
        step("Put 5 objects under prefix")
        for key in keys:
            put_object_bytes(s3_client, s3_bucket_name, key, b"n")
        step("List with MaxKeys=2")
        page = list_objects(s3_client, s3_bucket_name, prefix=f"{s3_object_key}/", max_keys=2)
        assert 1 <= len(page) <= 2
        step("List full prefix and confirm 5 keys")
        full = list_objects(s3_client, s3_bucket_name, prefix=f"{s3_object_key}/")
        assert set(full) == set(keys)
    finally:
        step("Cleanup: delete max-keys objects")
        delete_objects(s3_client, s3_bucket_name, keys)
