"""P0 CES S3 bucket/object sanity (NooBaa on CES)."""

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

pytestmark = [pytest.mark.sanity, pytest.mark.ces, pytest.mark.s3, pytest.mark.scale]


def test_endpoint_lists_buckets(s3_client) -> None:
    names = list_buckets(s3_client)
    assert isinstance(names, list)


def test_head_default_bucket(s3_client, s3_bucket_name: str) -> None:
    head_bucket(s3_client, s3_bucket_name)
    assert s3_bucket_name in list_buckets(s3_client)


def test_put_get_head_list_delete(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    body = b"zypper-s3-sanity-" + s3_object_key.encode()
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)
    try:
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == body
        meta = head_object(s3_client, s3_bucket_name, s3_object_key)
        assert int(meta["ContentLength"]) == len(body)
        assert s3_object_key in list_objects(s3_client, s3_bucket_name)
        delete_object(s3_client, s3_bucket_name, s3_object_key)
        assert s3_object_key not in list_objects(s3_client, s3_bucket_name)
    finally:
        try:
            delete_object(s3_client, s3_bucket_name, s3_object_key)
        except Exception:  # noqa: BLE001 - best-effort cleanup
            pass


def test_copy_object(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    body = b"copy-source"
    dest = f"{s3_object_key}-copy"
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)
    try:
        copy_object(s3_client, s3_bucket_name, s3_object_key, dest)
        assert get_object_bytes(s3_client, s3_bucket_name, dest) == body
    finally:
        delete_objects(s3_client, s3_bucket_name, [s3_object_key, dest])


def test_multi_object_delete(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    keys = [f"{s3_object_key}-{i}" for i in range(3)]
    try:
        for key in keys:
            put_object_bytes(s3_client, s3_bucket_name, key, b"x")
        delete_objects(s3_client, s3_bucket_name, keys)
        listed = list_objects(s3_client, s3_bucket_name, prefix=s3_object_key)
        assert listed == []
    finally:
        try:
            delete_objects(s3_client, s3_bucket_name, keys)
        except Exception:  # noqa: BLE001 - best-effort cleanup
            pass


def test_checksum_round_trip(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    body = bytes(range(256)) * 4
    digest = sha256_bytes(body)
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)
    try:
        assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, s3_object_key)) == digest
    finally:
        delete_object(s3_client, s3_bucket_name, s3_object_key)
