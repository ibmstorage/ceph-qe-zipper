"""Concurrent S3 workloads (plan S3-501 … S3-510 subset)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

import pytest

from framework.fixtures.s3_io import (
    delete_object,
    delete_objects,
    get_object_bytes,
    list_objects,
    put_object_bytes,
    sha256_bytes,
)

pytestmark = [
    pytest.mark.concurrency,
    pytest.mark.ces,
    pytest.mark.s3,
    pytest.mark.scale,
    pytest.mark.tier1,
]

_WORKERS = 5


def test_concurrent_put_distinct_keys(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-503/505: multiple concurrent PUTs to distinct keys succeed."""
    keys = [f"{s3_object_key}-{i}" for i in range(_WORKERS)]

    def _put(key: str) -> str:
        body = f"c-{key}".encode()
        put_object_bytes(s3_client, s3_bucket_name, key, body)
        return key

    try:
        with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
            list(pool.map(_put, keys))
        for key in keys:
            assert get_object_bytes(s3_client, s3_bucket_name, key) == f"c-{key}".encode()
    finally:
        delete_objects(s3_client, s3_bucket_name, keys)


def test_concurrent_get_distinct_keys(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-504: concurrent GETs return matching content."""
    keys = [f"{s3_object_key}-g{i}" for i in range(_WORKERS)]
    for key in keys:
        put_object_bytes(s3_client, s3_bucket_name, key, key.encode())
    try:

        def _get(key: str) -> bytes:
            return get_object_bytes(s3_client, s3_bucket_name, key)

        with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
            results = list(pool.map(_get, keys))
        assert results == [key.encode() for key in keys]
    finally:
        delete_objects(s3_client, s3_bucket_name, keys)


def test_concurrent_put_same_key_last_writer_wins(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-506: concurrent PUT same key — final object is one of the writers' bodies."""
    bodies = [f"writer-{i}".encode() for i in range(_WORKERS)]

    def _put(body: bytes) -> None:
        put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)

    try:
        with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
            list(pool.map(_put, bodies))
        got = get_object_bytes(s3_client, s3_bucket_name, s3_object_key)
        assert got in bodies
    finally:
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_mixed_put_get_list_delete(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-509: mixed concurrent PUT/GET/LIST/DELETE stays consistent."""
    prefix = s3_object_key
    keys = [f"{prefix}-m{i}" for i in range(_WORKERS)]

    def _work(index: int) -> None:
        key = keys[index]
        body = f"mix-{index}".encode()
        put_object_bytes(s3_client, s3_bucket_name, key, body)
        assert get_object_bytes(s3_client, s3_bucket_name, key) == body
        list_objects(s3_client, s3_bucket_name, prefix=prefix)
        delete_object(s3_client, s3_bucket_name, key)

    try:
        with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
            futures = [pool.submit(_work, i) for i in range(_WORKERS)]
            for fut in as_completed(futures):
                fut.result()
        assert list_objects(s3_client, s3_bucket_name, prefix=prefix) == []
    finally:
        delete_objects(s3_client, s3_bucket_name, keys)


def test_many_small_objects(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-510: many small objects under one prefix (lab-sized)."""
    n = 40
    keys = [f"{s3_object_key}/small-{i:03d}" for i in range(n)]
    try:
        for key in keys:
            put_object_bytes(s3_client, s3_bucket_name, key, b"x")
        listed = list_objects(s3_client, s3_bucket_name, prefix=f"{s3_object_key}/")
        assert set(listed) == set(keys)
        for key in keys:
            assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, key)) == sha256_bytes(
                b"x"
            )
    finally:
        delete_objects(s3_client, s3_bucket_name, keys)
