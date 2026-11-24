"""Multipart upload coverage (initiate, parts, complete, abort, negatives).

Markers: ``multipart``, ``tier1``, ``ces``, ``s3``, ``scale``.
TC range: S3-TC-090 … S3-TC-097 — see ``docs/s3-test-cases/09-multipart.md``.
Unsupported APIs → ``pytest.skip`` via ``skip_if_unsupported``.
"""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor, as_completed

import pytest

from framework.fixtures.s3_io import delete_object, get_object_bytes, put_object_bytes, sha256_bytes
from library.s3.client import (
    abort_multipart_upload,
    complete_multipart_upload,
    create_multipart_upload,
    list_multipart_uploads,
    list_parts,
    upload_part,
    upload_part_copy,
)
from tests.s3._support import completed_parts, multipart_parts_from_body, skip_if_unsupported, step

pytest.importorskip("botocore")
from botocore.exceptions import ClientError  # noqa: E402

pytestmark = [
    pytest.mark.multipart,
    pytest.mark.ces,
    pytest.mark.s3,
    pytest.mark.scale,
    pytest.mark.tier1,
]

# Non-final S3 parts must be >= 5 MiB on most implementations.
_PART_SIZE = 5 * 1024 * 1024


def test_multipart_initiate_upload_parts_list_complete_integrity(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-090: Initiate, upload parts (reordered), list, complete, SHA-256.

    Objective: Full MPU happy path with out-of-order UploadPart.
    Prerequisites: Common live S3; CreateMultipartUpload supported (else skip).
    Validates: ListParts has all part numbers; sha256(GET) == original body.
    Acceptance: Integrity match; incomplete upload aborted / object deleted on failure.
    """
    body = os.urandom(2 * _PART_SIZE + 1024)
    digest = sha256_bytes(body)
    chunks = multipart_parts_from_body(body, part_size=_PART_SIZE)
    step("Initiate multipart upload")
    try:
        upload_id = create_multipart_upload(s3_client, s3_bucket_name, s3_object_key)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="CreateMultipartUpload")

    etags: list[tuple[int, str]] = []
    try:
        step("Upload parts out of order, list, and complete")
        # Upload out of order: part 2 then part 1 then part 3 (S3-204 reorder).
        order = list(range(1, len(chunks) + 1))
        order = order[1:] + order[:1]
        for part_number in order:
            chunk = chunks[part_number - 1]
            etag = upload_part(
                s3_client,
                s3_bucket_name,
                s3_object_key,
                upload_id=upload_id,
                part_number=part_number,
                body=chunk,
            )
            etags.append((part_number, etag))
        listed = list_parts(s3_client, s3_bucket_name, s3_object_key, upload_id=upload_id)
        assert {int(item["PartNumber"]) for item in listed} == set(range(1, len(chunks) + 1))
        complete_multipart_upload(
            s3_client,
            s3_bucket_name,
            s3_object_key,
            upload_id=upload_id,
            parts=completed_parts(sorted(etags)),
        )
        upload_id = ""
        step("Confirm SHA-256 of completed object")
        assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, s3_object_key)) == digest
    finally:
        step("Cleanup: abort incomplete upload and delete object")
        if upload_id:
            try:
                abort_multipart_upload(
                    s3_client, s3_bucket_name, s3_object_key, upload_id=upload_id
                )
            except ClientError:
                pass
        try:
            delete_object(s3_client, s3_bucket_name, s3_object_key)
        except ClientError:
            pass


def test_multipart_abort_and_list_incomplete(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-091: List incomplete MPU then Abort removes it.

    Objective: Incomplete uploads are listable and Abort clears the upload id.
    Prerequisites: Common live S3; CreateMultipartUpload supported (else skip).
    Validates: UploadId in ListMultipartUploads before abort; absent after.
    Acceptance: Abort succeeds; no leftover incomplete upload for that id.
    """
    step("Initiate multipart upload")
    try:
        upload_id = create_multipart_upload(s3_client, s3_bucket_name, s3_object_key)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="CreateMultipartUpload")
    try:
        step("Upload one part and confirm the upload id is listed")
        upload_part(
            s3_client,
            s3_bucket_name,
            s3_object_key,
            upload_id=upload_id,
            part_number=1,
            body=os.urandom(_PART_SIZE),
        )
        pending = list_multipart_uploads(s3_client, s3_bucket_name, prefix=s3_object_key)
        assert any(str(item.get("UploadId")) == upload_id for item in pending)
        aborted_id = upload_id
        step("Abort multipart upload")
        abort_multipart_upload(s3_client, s3_bucket_name, s3_object_key, upload_id=upload_id)
        upload_id = ""
        step("Confirm upload id is absent after abort")
        pending_after = list_multipart_uploads(s3_client, s3_bucket_name, prefix=s3_object_key)
        assert all(str(item.get("UploadId")) != aborted_id for item in pending_after)
    finally:
        step("Cleanup: abort leftover upload")
        if upload_id:
            try:
                abort_multipart_upload(
                    s3_client, s3_bucket_name, s3_object_key, upload_id=upload_id
                )
            except ClientError:
                pass


def test_multipart_retry_same_part_number(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-092: Re-upload same PartNumber; last body wins.

    Objective: Retrying UploadPart for the same part number replaces prior data.
    Prerequisites: Common live S3; MPU supported (else skip).
    Validates: Completed object bytes and SHA-256 match the last part-1 body + tail.
    Acceptance: Content matches last upload; cleanup abort/delete.
    """
    first = os.urandom(_PART_SIZE)
    second = os.urandom(_PART_SIZE)
    tail = os.urandom(1024)
    body = second + tail
    digest = sha256_bytes(body)
    step("Initiate multipart upload")
    try:
        upload_id = create_multipart_upload(s3_client, s3_bucket_name, s3_object_key)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="CreateMultipartUpload")
    try:
        step("Re-upload part 1 and complete with last body")
        upload_part(
            s3_client,
            s3_bucket_name,
            s3_object_key,
            upload_id=upload_id,
            part_number=1,
            body=first,
        )
        etag1 = upload_part(
            s3_client,
            s3_bucket_name,
            s3_object_key,
            upload_id=upload_id,
            part_number=1,
            body=second,
        )
        etag2 = upload_part(
            s3_client,
            s3_bucket_name,
            s3_object_key,
            upload_id=upload_id,
            part_number=2,
            body=tail,
        )
        complete_multipart_upload(
            s3_client,
            s3_bucket_name,
            s3_object_key,
            upload_id=upload_id,
            parts=completed_parts([(1, etag1), (2, etag2)]),
        )
        upload_id = ""
        step("Confirm GET body and SHA-256 match last upload")
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == body
        assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, s3_object_key)) == digest
    finally:
        step("Cleanup: abort incomplete upload and delete object")
        if upload_id:
            try:
                abort_multipart_upload(
                    s3_client, s3_bucket_name, s3_object_key, upload_id=upload_id
                )
            except ClientError:
                pass
        try:
            delete_object(s3_client, s3_bucket_name, s3_object_key)
        except ClientError:
            pass


def test_multipart_invalid_part_number_rejected(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-093: PartNumber 0 is rejected.

    Objective: Invalid part numbers fail UploadPart.
    Prerequisites: Common live S3; MPU supported (else skip).
    Validates: UploadPart(part_number=0) raises ClientError.
    Acceptance: Error raised; MPU aborted in finally.
    """
    step("Initiate multipart upload")
    try:
        upload_id = create_multipart_upload(s3_client, s3_bucket_name, s3_object_key)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="CreateMultipartUpload")
    try:
        step("Expect UploadPart with part number 0 to fail")
        with pytest.raises(ClientError):
            upload_part(
                s3_client,
                s3_bucket_name,
                s3_object_key,
                upload_id=upload_id,
                part_number=0,
                body=os.urandom(1024),
            )
    finally:
        step("Cleanup: abort multipart upload")
        try:
            abort_multipart_upload(s3_client, s3_bucket_name, s3_object_key, upload_id=upload_id)
        except ClientError:
            pass


def test_multipart_complete_with_missing_part_fails(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-094: CompleteMultipartUpload with missing part fails.

    Objective: Completing with a non-uploaded part etag is rejected.
    Prerequisites: Common live S3; MPU supported (else skip).
    Validates: Complete with fabricated part 2 raises ClientError.
    Acceptance: Failure; MPU aborted in finally.
    """
    step("Initiate multipart upload")
    try:
        upload_id = create_multipart_upload(s3_client, s3_bucket_name, s3_object_key)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="CreateMultipartUpload")
    try:
        step("Upload part 1")
        etag = upload_part(
            s3_client,
            s3_bucket_name,
            s3_object_key,
            upload_id=upload_id,
            part_number=1,
            body=os.urandom(_PART_SIZE),
        )
        step("Expect complete with missing part 2 to fail")
        with pytest.raises(ClientError):
            complete_multipart_upload(
                s3_client,
                s3_bucket_name,
                s3_object_key,
                upload_id=upload_id,
                parts=completed_parts([(1, etag), (2, '"missing"')]),
            )
    finally:
        step("Cleanup: abort multipart upload")
        try:
            abort_multipart_upload(s3_client, s3_bucket_name, s3_object_key, upload_id=upload_id)
        except ClientError:
            pass


def test_multipart_concurrent_parts(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-095: Concurrent UploadPart then complete.

    Objective: Parallel part uploads compose a correct object.
    Prerequisites: Common live S3; MPU supported (else skip).
    Validates: sha256(GET) == original 3×5MiB body.
    Acceptance: Integrity match; cleanup on failure.
    """
    body = os.urandom(3 * _PART_SIZE)
    digest = sha256_bytes(body)
    chunks = multipart_parts_from_body(body, part_size=_PART_SIZE)
    step("Initiate multipart upload")
    try:
        upload_id = create_multipart_upload(s3_client, s3_bucket_name, s3_object_key)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="CreateMultipartUpload")
    etags: list[tuple[int, str]] = []
    try:
        step("Upload parts concurrently and complete")

        def _one(part_number: int) -> tuple[int, str]:
            etag = upload_part(
                s3_client,
                s3_bucket_name,
                s3_object_key,
                upload_id=upload_id,
                part_number=part_number,
                body=chunks[part_number - 1],
            )
            return part_number, etag

        with ThreadPoolExecutor(max_workers=len(chunks)) as pool:
            futures = [pool.submit(_one, n) for n in range(1, len(chunks) + 1)]
            for fut in as_completed(futures):
                etags.append(fut.result())
        complete_multipart_upload(
            s3_client,
            s3_bucket_name,
            s3_object_key,
            upload_id=upload_id,
            parts=completed_parts(sorted(etags)),
        )
        upload_id = ""
        step("Confirm SHA-256 of completed object")
        assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, s3_object_key)) == digest
    finally:
        step("Cleanup: abort incomplete upload and delete object")
        if upload_id:
            try:
                abort_multipart_upload(
                    s3_client, s3_bucket_name, s3_object_key, upload_id=upload_id
                )
            except ClientError:
                pass
        try:
            delete_object(s3_client, s3_bucket_name, s3_object_key)
        except ClientError:
            pass


def test_multipart_part_copy_from_existing_object(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-096: UploadPartCopy from an existing object.

    Objective: Part copy composes an object matching the source bytes.
    Prerequisites: Common live S3; CreateMultipartUpload and UploadPartCopy supported (else skip).
    Validates: GET completed object == source body.
    Acceptance: Content match; source and dest deleted; skip if API absent.
    """
    source_key = f"{s3_object_key}-src"
    source_body = os.urandom(_PART_SIZE)
    step("Put source object for part copy")
    put_object_bytes(s3_client, s3_bucket_name, source_key, source_body)
    step("Initiate multipart upload")
    try:
        upload_id = create_multipart_upload(s3_client, s3_bucket_name, s3_object_key)
    except ClientError as exc:
        step("Cleanup: delete source object")
        delete_object(s3_client, s3_bucket_name, source_key)
        skip_if_unsupported(exc, feature="CreateMultipartUpload")
    try:
        step("Copy part from source object")
        try:
            etag = upload_part_copy(
                s3_client,
                s3_bucket_name,
                s3_object_key,
                upload_id=upload_id,
                part_number=1,
                copy_source={"Bucket": s3_bucket_name, "Key": source_key},
            )
        except ClientError as exc:
            skip_if_unsupported(exc, feature="UploadPartCopy")
        step("Complete upload and confirm GET matches source")
        complete_multipart_upload(
            s3_client,
            s3_bucket_name,
            s3_object_key,
            upload_id=upload_id,
            parts=completed_parts([(1, etag)]),
        )
        upload_id = ""
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == source_body
    finally:
        step("Cleanup: abort upload and delete source and dest")
        if upload_id:
            try:
                abort_multipart_upload(
                    s3_client, s3_bucket_name, s3_object_key, upload_id=upload_id
                )
            except ClientError:
                pass
        for key in (s3_object_key, source_key):
            try:
                delete_object(s3_client, s3_bucket_name, key)
            except ClientError:
                pass


def test_multipart_abort_then_fresh_complete(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-097: Abort an in-flight MPU, then complete a fresh upload on the same key.

    Objective: Cancel mid-upload does not block a later successful MPU (RGW cancel intent).
    Prerequisites: Common live S3; MPU supported (else skip).
    Validates: After abort, a new initiate/upload/complete yields the expected body.
    Acceptance: GET body matches; cleanup delete.
    """
    body = os.urandom(_PART_SIZE) + os.urandom(2048)
    digest = sha256_bytes(body)
    chunks = multipart_parts_from_body(body, part_size=_PART_SIZE)
    step("Initiate MPU and upload one part, then abort")
    try:
        upload_id = create_multipart_upload(s3_client, s3_bucket_name, s3_object_key)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="CreateMultipartUpload")
    try:
        upload_part(
            s3_client,
            s3_bucket_name,
            s3_object_key,
            upload_id=upload_id,
            part_number=1,
            body=chunks[0],
        )
        abort_multipart_upload(s3_client, s3_bucket_name, s3_object_key, upload_id=upload_id)
        upload_id = ""
        step("Fresh MPU on same key to completion")
        upload_id = create_multipart_upload(s3_client, s3_bucket_name, s3_object_key)
        etags: list[tuple[int, str]] = []
        for number, chunk in enumerate(chunks, start=1):
            etag = upload_part(
                s3_client,
                s3_bucket_name,
                s3_object_key,
                upload_id=upload_id,
                part_number=number,
                body=chunk,
            )
            etags.append((number, etag))
        complete_multipart_upload(
            s3_client,
            s3_bucket_name,
            s3_object_key,
            upload_id=upload_id,
            parts=completed_parts(etags),
        )
        upload_id = ""
        step("Confirm GET SHA-256 matches cancelled-then-completed body")
        assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, s3_object_key)) == digest
    finally:
        step("Cleanup: abort leftover and delete object")
        if upload_id:
            try:
                abort_multipart_upload(
                    s3_client, s3_bucket_name, s3_object_key, upload_id=upload_id
                )
            except ClientError:
                pass
        try:
            delete_object(s3_client, s3_bucket_name, s3_object_key)
        except ClientError:
            pass
