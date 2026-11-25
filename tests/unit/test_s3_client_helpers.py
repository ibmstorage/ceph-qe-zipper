"""Pure S3 helper unit tests (no cloud)."""

from __future__ import annotations

from typing import Any

from framework.fixtures.s3_io import s3_endpoint_urls
from library.s3.client import get_object_bytes, list_objects_delimited, sha256_bytes
from tests.s3._support import completed_parts, deny_all_policy, multipart_parts_from_body


class _FakeBody:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def read(self) -> bytes:
        return self._data


class _FakeS3:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def get_object(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        return {"Body": _FakeBody(b"0123456789")}

    def list_objects_v2(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        return {
            "Contents": [{"Key": "p/root.txt"}],
            "CommonPrefixes": [{"Prefix": "p/dir-a/"}, {"Prefix": "p/dir-b/"}],
        }


def test_sha256_bytes() -> None:
    assert sha256_bytes(b"abc") == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


def test_get_object_bytes_passes_range() -> None:
    client = _FakeS3()
    assert get_object_bytes(client, "b", "k", byte_range="bytes=0-3") == b"0123456789"
    assert client.calls[0]["Range"] == "bytes=0-3"


def test_list_objects_delimited() -> None:
    client = _FakeS3()
    keys, prefixes = list_objects_delimited(client, "b", prefix="p/", delimiter="/")
    assert keys == ["p/root.txt"]
    assert prefixes == ["p/dir-a/", "p/dir-b/"]
    assert client.calls[0]["Delimiter"] == "/"
    assert client.calls[0]["Prefix"] == "p/"


def test_list_objects_passes_max_keys() -> None:
    from library.s3.client import list_objects

    client = _FakeS3()
    assert list_objects(client, "b", prefix="p/", max_keys=2) == ["p/root.txt"]
    assert client.calls[0]["MaxKeys"] == 2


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
