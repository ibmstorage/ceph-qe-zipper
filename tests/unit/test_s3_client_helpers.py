"""Pure S3 helper unit tests (no cloud)."""

from __future__ import annotations

from framework.fixtures.s3_io import s3_endpoint_urls
from library.s3.client import sha256_bytes
from tests.s3._support import completed_parts, deny_all_policy, multipart_parts_from_body


def test_sha256_bytes() -> None:
    assert sha256_bytes(b"abc") == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


def test_s3_endpoint_urls() -> None:
    assert s3_endpoint_urls(("10.0.0.1", "10.0.0.2"), 6001) == [
        "http://10.0.0.1:6001",
        "http://10.0.0.2:6001",
    ]
    assert s3_endpoint_urls(("10.0.0.1",), 6443, scheme="https") == [
        "https://10.0.0.1:6443",
    ]


def test_multipart_parts_helpers() -> None:
    parts = multipart_parts_from_body(b"abcdefghij", part_size=4)
    assert parts == [b"abcd", b"efgh", b"ij"]
    assert completed_parts([(2, "b"), (1, "a")]) == [
        {"ETag": "b", "PartNumber": 2},
        {"ETag": "a", "PartNumber": 1},
    ]


def test_deny_object_io_policy_mentions_bucket() -> None:
    text = deny_all_policy("zypper-test")
    assert "zypper-test" in text
    assert "Deny" in text
    assert "GetObject" in text
    assert "s3:*" not in text  # must not lock DeleteBucketPolicy on shared buckets
