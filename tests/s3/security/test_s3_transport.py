"""Validate CES S3 over both HTTP (:6001) and HTTPS (:6443)."""

from __future__ import annotations

from typing import Any

import pytest

from constants.defaults import S3_DEFAULT_PORT, S3_DEFAULT_SSL_PORT
from framework.fixtures.s3_io import (
    build_s3_client_with_ces_fallback,
    delete_object,
    get_object_bytes,
    put_object_bytes,
    sha256_bytes,
)

pytestmark = [
    pytest.mark.security,
    pytest.mark.ces,
    pytest.mark.s3,
    pytest.mark.scale,
    pytest.mark.sanity,
]


def _put_get_round_trip(
    *,
    ces_addresses: tuple[str, ...],
    port: int,
    scheme: str,
    access_key: str,
    secret_key: str,
    bucket: str,
    key: str,
    body: bytes,
) -> None:
    client, endpoint = build_s3_client_with_ces_fallback(
        ces_addresses=ces_addresses,
        port=port,
        access_key=access_key,
        secret_key=secret_key,
        scheme=scheme,
    )
    put_object_bytes(client, bucket, key, body)
    try:
        got = get_object_bytes(client, bucket, key)
        assert got == body
        assert sha256_bytes(got) == sha256_bytes(body)
    finally:
        delete_object(client, bucket, key)
    assert endpoint.startswith(f"{scheme}://")


def test_http_put_get(
    ces_addresses: tuple[str, ...],
    s3_credentials: tuple[str, str],
    s3_bucket_name: str,
    s3_object_key: str,
    s3_manifest: dict[str, Any],
) -> None:
    """HTTP on ENDPOINT_PORT (lab requires ALLOW_HTTP=true)."""
    if s3_manifest.get("allow_http") is False:
        pytest.skip("ALLOW_HTTP is false; enable HTTP or use the HTTPS transport test")
    access_key, secret_key = s3_credentials
    port = int(s3_manifest.get("port") or S3_DEFAULT_PORT)
    body = b"http-transport-" + s3_object_key.encode()
    _put_get_round_trip(
        ces_addresses=ces_addresses,
        port=port,
        scheme="http",
        access_key=access_key,
        secret_key=secret_key,
        bucket=s3_bucket_name,
        key=f"{s3_object_key}-http",
        body=body,
    )


def test_https_put_get(
    ces_addresses: tuple[str, ...],
    s3_credentials: tuple[str, str],
    s3_bucket_name: str,
    s3_object_key: str,
    s3_manifest: dict[str, Any],
) -> None:
    """HTTPS on ENDPOINT_SSL_PORT (default 6443; self-signed certs not verified)."""
    access_key, secret_key = s3_credentials
    ssl_port = int(s3_manifest.get("ssl_port") or S3_DEFAULT_SSL_PORT)
    body = b"https-transport-" + s3_object_key.encode()
    _put_get_round_trip(
        ces_addresses=ces_addresses,
        port=ssl_port,
        scheme="https",
        access_key=access_key,
        secret_key=secret_key,
        bucket=s3_bucket_name,
        key=f"{s3_object_key}-https",
        body=body,
    )
