"""P0 CES S3 data integrity (SHA-256, not ETag-only)."""

from __future__ import annotations

import os

import pytest

from framework.fixtures.s3_io import delete_object, get_object_bytes, put_object_bytes, sha256_bytes

pytestmark = [
    pytest.mark.integrity,
    pytest.mark.ces,
    pytest.mark.s3,
    pytest.mark.scale,
]


def test_s3_103_104_zero_byte(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"")
    try:
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == b""
    finally:
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_s3_105_binary_integrity(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    body = os.urandom(64 * 1024)
    digest = sha256_bytes(body)
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)
    try:
        assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, s3_object_key)) == digest
    finally:
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_s3_106_107_large_object(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    # Lab-friendly "large": 8 MiB (multipart suites cover bigger later).
    body = os.urandom(8 * 1024 * 1024)
    digest = sha256_bytes(body)
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)
    try:
        assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, s3_object_key)) == digest
    finally:
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_s3_108_109_overwrite(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"first")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"second-content")
    try:
        got = get_object_bytes(s3_client, s3_bucket_name, s3_object_key)
        assert got == b"second-content"
        assert sha256_bytes(got) == sha256_bytes(b"second-content")
    finally:
        delete_object(s3_client, s3_bucket_name, s3_object_key)
