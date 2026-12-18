"""Zipper / ZGW transport security (HTTP :8000 + HTTPS :8443).

Lab Zipper daemon dual-listens; CES NooBaa uses VIP :6001 / :6443.
"""

from __future__ import annotations

from typing import Any

import pytest

from framework.fixtures.s3_io import (
    delete_object,
    get_object_bytes,
    put_object_bytes,
    sha256_bytes,
)
from library.s3.client import S3ClientConfig, build_s3_client
from tests.s3._support import step

pytestmark = [
    pytest.mark.zipper,
    pytest.mark.zipper_security,
    pytest.mark.security,
    pytest.mark.scale,
]


def test_http_put_get(
    ces_addresses: tuple[str, ...],
    s3_credentials: tuple[str, str],
    s3_bucket_name: str,
    s3_object_key: str,
    s3_port: int,
) -> None:
    """S3-TC-030 (Zipper): HTTP put/get on Zipper endpoint port."""
    access_key, secret_key = s3_credentials
    endpoint = f"http://{ces_addresses[0]}:{s3_port}"
    client = build_s3_client(
        S3ClientConfig(
            endpoint_url=endpoint,
            access_key=access_key,
            secret_key=secret_key,
            verify_ssl=False,
        )
    )
    key = f"{s3_object_key}-http"
    body = b"http-transport-" + s3_object_key.encode()
    step("HTTP put/get round-trip on %s", endpoint)
    put_object_bytes(client, s3_bucket_name, key, body)
    try:
        got = get_object_bytes(client, s3_bucket_name, key)
        assert got == body
        assert sha256_bytes(got) == sha256_bytes(body)
    finally:
        delete_object(client, s3_bucket_name, key)


def test_https_put_get(
    zipper_https_endpoint: str,
    s3_credentials: tuple[str, str],
    s3_bucket_name: str,
    s3_object_key: str,
    zipper_https_s3_client: Any,
) -> None:
    """S3-TC-031 (Zipper): HTTPS put/get on Zipper ssl_port (lab self-signed)."""
    del zipper_https_s3_client  # connectivity proven by fixture; use fresh client below
    access_key, secret_key = s3_credentials
    client = build_s3_client(
        S3ClientConfig(
            endpoint_url=zipper_https_endpoint,
            access_key=access_key,
            secret_key=secret_key,
            verify_ssl=False,
        )
    )
    key = f"{s3_object_key}-https"
    body = b"https-transport-" + s3_object_key.encode()
    step("HTTPS put/get round-trip on %s", zipper_https_endpoint)
    put_object_bytes(client, s3_bucket_name, key, body)
    try:
        got = get_object_bytes(client, s3_bucket_name, key)
        assert got == body
        assert sha256_bytes(got) == sha256_bytes(body)
    finally:
        delete_object(client, s3_bucket_name, key)
