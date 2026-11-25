"""Concurrent S3 workloads (lab-sized worker count).

Markers: ``concurrency``, ``tier1``, ``ces``, ``s3``, ``scale``.
TC range: S3-TC-100 … S3-TC-104 — see ``docs/s3-test-cases.md``.
"""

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
from tests.s3._support import step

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
    """S3-TC-100: Concurrent PUT to distinct keys.

    Objective: Parallel writers to different keys all succeed.
    Prerequisites: Common live S3.
    Validates: Each GET matches the body written for that key.
    Acceptance: All workers succeed; keys deleted in finally.
    """
    keys = [f"{s3_object_key}-{i}" for i in range(_WORKERS)]

    def _put(key: str) -> str:
        body = f"c-{key}".encode()
        put_object_bytes(s3_client, s3_bucket_name, key, body)
        return key

    try:
        step("Concurrent PUT of %s distinct keys", _WORKERS)
        with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
            list(pool.map(_put, keys))
        step("Confirm GET body matches each put")
        for key in keys:
            assert get_object_bytes(s3_client, s3_bucket_name, key) == f"c-{key}".encode()
    finally:
        step("Cleanup: delete concurrent keys")
        delete_objects(s3_client, s3_bucket_name, keys)


def test_concurrent_get_distinct_keys(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-101: Concurrent GET of distinct keys.

    Objective: Parallel readers return correct bodies.
    Prerequisites: Common live S3; keys pre-seeded.
    Validates: Parallel GET results equal expected bodies in key order.
    Acceptance: Exact match; keys deleted in finally.
    """
    keys = [f"{s3_object_key}-g{i}" for i in range(_WORKERS)]
    step("Seed %s keys for concurrent GET", _WORKERS)
    for key in keys:
        put_object_bytes(s3_client, s3_bucket_name, key, key.encode())
    try:

        def _get(key: str) -> bytes:
            return get_object_bytes(s3_client, s3_bucket_name, key)

        step("Concurrent GET and confirm bodies")
        with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
            results = list(pool.map(_get, keys))
        assert results == [key.encode() for key in keys]
    finally:
        step("Cleanup: delete seeded keys")
        delete_objects(s3_client, s3_bucket_name, keys)


def test_concurrent_put_same_key_last_writer_wins(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-102: Concurrent PUT same key — one writer wins.

    Objective: Same-key race leaves a coherent final object.
    Prerequisites: Common live S3.
    Validates: Final GET body is one of the concurrent writers' payloads.
    Acceptance: Body ∈ writers; key deleted in finally.
    """
    bodies = [f"writer-{i}".encode() for i in range(_WORKERS)]

    def _put(body: bytes) -> None:
        put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)

    try:
        step("Concurrent PUT of same key from %s writers", _WORKERS)
        with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
            list(pool.map(_put, bodies))
        step("Confirm final GET body is one writer payload")
        got = get_object_bytes(s3_client, s3_bucket_name, s3_object_key)
        assert got in bodies
    finally:
        step("Cleanup: delete object")
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_mixed_put_get_list_delete(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-103: Mixed concurrent PUT/GET/LIST/DELETE.

    Objective: Mixed ops under concurrency complete without corruption.
    Prerequisites: Common live S3.
    Validates: Each worker's GET matches its PUT; prefix list empty after all deletes.
    Acceptance: No worker exception; leftovers cleaned in finally.
    """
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
        step("Mixed concurrent PUT/GET/LIST/DELETE")
        with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
            futures = [pool.submit(_work, i) for i in range(_WORKERS)]
            for fut in as_completed(futures):
                fut.result()
        step("Confirm prefix list is empty after deletes")
        assert list_objects(s3_client, s3_bucket_name, prefix=prefix) == []
    finally:
        step("Cleanup: delete leftover keys")
        delete_objects(s3_client, s3_bucket_name, keys)


def test_many_small_objects(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-104: Many small objects under one prefix.

    Objective: List/get integrity for 40 small objects (lab-sized).
    Prerequisites: Common live S3.
    Validates: List set equals put keys; each GET SHA-256 matches ``b"x"``.
    Acceptance: Full set listed; all objects deleted in finally.
    """
    n = 40
    keys = [f"{s3_object_key}/small-{i:03d}" for i in range(n)]
    try:
        step("Put %s small objects under one prefix", n)
        for key in keys:
            put_object_bytes(s3_client, s3_bucket_name, key, b"x")
        step("List prefix and confirm SHA-256 of each object")
        listed = list_objects(s3_client, s3_bucket_name, prefix=f"{s3_object_key}/")
        assert set(listed) == set(keys)
        for key in keys:
            assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, key)) == sha256_bytes(
                b"x"
            )
    finally:
        step("Cleanup: delete small objects")
        delete_objects(s3_client, s3_bucket_name, keys)
