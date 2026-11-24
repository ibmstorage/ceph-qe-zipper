"""P0 CES S3 data integrity (SHA-256, not ETag-only).

Markers: ``integrity``, ``ces``, ``s3``, ``scale``.
TC range: S3-TC-010 … S3-TC-013 — see ``docs/s3-test-cases.md``.
"""

from __future__ import annotations

import os

import pytest

from framework.fixtures.s3_io import delete_object, get_object_bytes, put_object_bytes, sha256_bytes
from tests.s3._support import step

pytestmark = [
    pytest.mark.integrity,
    pytest.mark.ces,
    pytest.mark.s3,
    pytest.mark.scale,
]


def test_zero_byte_object(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    """S3-TC-010: Empty object put/get.

    Objective: Zero-byte objects are stored and retrieved correctly.
    Prerequisites: Common live S3.
    Validates: GET returns ``b""``.
    Acceptance: Exact empty body; object deleted in finally.
    """
    step("Put zero-byte object")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"")
    try:
        step("Confirm GET body is empty")
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == b""
    finally:
        step("Cleanup: delete object")
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_binary_integrity(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    """S3-TC-011: Random binary integrity (64 KiB).

    Objective: Arbitrary binary payloads survive put/get without corruption.
    Prerequisites: Common live S3.
    Validates: sha256(GET) == sha256(PUT) for ``os.urandom(64 KiB)``.
    Acceptance: Digests match; object deleted in finally.
    """
    body = os.urandom(64 * 1024)
    digest = sha256_bytes(body)
    step("Put 64 KiB random object")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)
    try:
        step("Confirm SHA-256 of GET matches put")
        assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, s3_object_key)) == digest
    finally:
        step("Cleanup: delete object")
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_large_object(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    """S3-TC-012: Large single-PUT object (~8 MiB).

    Objective: Lab-sized large object integrity (multipart covers bigger MPU cases).
    Prerequisites: Common live S3; enough FS space on the bucket path.
    Validates: sha256(GET) == sha256(PUT) for 8 MiB random data.
    Acceptance: Digests match; object deleted in finally.
    """
    body = os.urandom(8 * 1024 * 1024)
    digest = sha256_bytes(body)
    step("Put 8 MiB object")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)
    try:
        step("Confirm SHA-256 of GET matches put")
        assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, s3_object_key)) == digest
    finally:
        step("Cleanup: delete object")
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_overwrite_object(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    """S3-TC-013: Overwrite same key; latest content wins.

    Objective: Second PUT replaces the object body for a non-versioned (or current) key.
    Prerequisites: Common live S3.
    Validates: GET body and SHA-256 match the second write only.
    Acceptance: ``second-content`` retrieved; object deleted in finally.
    """
    step("Put first body then overwrite same key")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"first")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"second-content")
    try:
        step("Confirm GET matches second body")
        got = get_object_bytes(s3_client, s3_bucket_name, s3_object_key)
        assert got == b"second-content"
        assert sha256_bytes(got) == sha256_bytes(b"second-content")
    finally:
        step("Cleanup: delete object")
        delete_object(s3_client, s3_bucket_name, s3_object_key)
