"""Pure S3 helper unit tests (no cloud)."""

from __future__ import annotations

from framework.fixtures.s3_io import s3_endpoint_urls
from library.s3.client import sha256_bytes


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
