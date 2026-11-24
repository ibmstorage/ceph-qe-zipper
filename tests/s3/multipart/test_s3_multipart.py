"""Multipart upload coverage (plan S3-201 … S3-215)."""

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
from tests.s3._support import completed_parts, multipart_parts_from_body, skip_if_unsupported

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
    """S3-201…206: initiate, upload parts (incl. reorder), list, complete, SHA-256."""
    body = os.urandom(2 * _PART_SIZE + 1024)
    digest = sha256_bytes(body)
    chunks = multipart_parts_from_body(body, part_size=_PART_SIZE)
    try:
        upload_id = create_multipart_upload(s3_client, s3_bucket_name, s3_object_key)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="CreateMultipartUpload")

    etags: list[tuple[int, str]] = []
    try:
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
        assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, s3_object_key)) == digest
    finally:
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
    """S3-207, S3-208: abort leaves no object; incomplete upload listable before abort."""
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
            body=os.urandom(_PART_SIZE),
        )
        pending = list_multipart_uploads(s3_client, s3_bucket_name, prefix=s3_object_key)
        assert any(str(item.get("UploadId")) == upload_id for item in pending)
        aborted_id = upload_id
        abort_multipart_upload(s3_client, s3_bucket_name, s3_object_key, upload_id=upload_id)
        upload_id = ""
        pending_after = list_multipart_uploads(s3_client, s3_bucket_name, prefix=s3_object_key)
        assert all(str(item.get("UploadId")) != aborted_id for item in pending_after)
    finally:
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
    """S3-209: re-upload same part number; completion uses last ETag."""
    first = os.urandom(_PART_SIZE)
    second = os.urandom(_PART_SIZE)
    tail = os.urandom(1024)
    body = second + tail
    digest = sha256_bytes(body)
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
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == body
        assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, s3_object_key)) == digest
    finally:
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
    """S3-210: invalid part number is rejected."""
    try:
        upload_id = create_multipart_upload(s3_client, s3_bucket_name, s3_object_key)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="CreateMultipartUpload")
    try:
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
        try:
            abort_multipart_upload(s3_client, s3_bucket_name, s3_object_key, upload_id=upload_id)
        except ClientError:
            pass


def test_multipart_complete_with_missing_part_fails(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-211, S3-212: complete with bogus/missing part info fails."""
    try:
        upload_id = create_multipart_upload(s3_client, s3_bucket_name, s3_object_key)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="CreateMultipartUpload")
    try:
        etag = upload_part(
            s3_client,
            s3_bucket_name,
            s3_object_key,
            upload_id=upload_id,
            part_number=1,
            body=os.urandom(_PART_SIZE),
        )
        with pytest.raises(ClientError):
            complete_multipart_upload(
                s3_client,
                s3_bucket_name,
                s3_object_key,
                upload_id=upload_id,
                parts=completed_parts([(1, etag), (2, '"missing"')]),
            )
    finally:
        try:
            abort_multipart_upload(s3_client, s3_bucket_name, s3_object_key, upload_id=upload_id)
        except ClientError:
            pass


def test_multipart_concurrent_parts(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-214: upload parts concurrently then complete with integrity check."""
    body = os.urandom(3 * _PART_SIZE)
    digest = sha256_bytes(body)
    chunks = multipart_parts_from_body(body, part_size=_PART_SIZE)
    try:
        upload_id = create_multipart_upload(s3_client, s3_bucket_name, s3_object_key)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="CreateMultipartUpload")
    etags: list[tuple[int, str]] = []
    try:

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
        assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, s3_object_key)) == digest
    finally:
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
    """S3-215: UploadPartCopy from an existing object when supported."""
    source_key = f"{s3_object_key}-src"
    source_body = os.urandom(_PART_SIZE)
    put_object_bytes(s3_client, s3_bucket_name, source_key, source_body)
    try:
        upload_id = create_multipart_upload(s3_client, s3_bucket_name, s3_object_key)
    except ClientError as exc:
        delete_object(s3_client, s3_bucket_name, source_key)
        skip_if_unsupported(exc, feature="CreateMultipartUpload")
    try:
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
