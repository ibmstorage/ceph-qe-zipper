"""CES S3 transport: HTTP (:6001) and HTTPS (:6443).

Markers: ``security``, ``sanity``, ``ces``, ``s3``, ``scale``.
TC range: S3-TC-030 … S3-TC-031 — see ``docs/s3-test-cases.md``.
"""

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
from tests.s3._support import step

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
    step("Put object over %s and confirm GET body and SHA-256", scheme)
    put_object_bytes(client, bucket, key, body)
    try:
        got = get_object_bytes(client, bucket, key)
        assert got == body
        assert sha256_bytes(got) == sha256_bytes(body)
    finally:
        step("Cleanup: delete object")
        delete_object(client, bucket, key)
    step("Confirm client endpoint uses %s", scheme)
    assert endpoint.startswith(f"{scheme}://")


def test_http_put_get(
    ces_addresses: tuple[str, ...],
    s3_credentials: tuple[str, str],
    s3_bucket_name: str,
    s3_object_key: str,
    s3_manifest: dict[str, Any],
) -> None:
    """S3-TC-030: HTTP put/get on ENDPOINT_PORT.

    Objective: Lab HTTP path works when ALLOW_HTTP=true.
    Prerequisites: Common live S3; ``s3_manifest.allow_http`` is not false (else skip).
    Validates: Body + SHA-256 match; client endpoint uses ``http://``.
    Acceptance: Round-trip succeeds on :6001 (or configured HTTP port); object deleted.
    """
    if s3_manifest.get("allow_http") is False:
        pytest.skip("ALLOW_HTTP is false; enable HTTP or use the HTTPS transport test")
    access_key, secret_key = s3_credentials
    port = int(s3_manifest.get("port") or S3_DEFAULT_PORT)
    body = b"http-transport-" + s3_object_key.encode()
    step("HTTP put/get round-trip on port %s", port)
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
    """S3-TC-031: HTTPS put/get on ENDPOINT_SSL_PORT.

    Objective: TLS endpoint serves authenticated object IO (lab: verify SSL disabled).
    Prerequisites: Common live S3; SSL port in manifest (default 6443).
    Validates: Body + SHA-256 match; client endpoint uses ``https://``.
    Acceptance: Round-trip succeeds; object deleted.
    """
    access_key, secret_key = s3_credentials
    ssl_port = int(s3_manifest.get("ssl_port") or S3_DEFAULT_SSL_PORT)
    body = b"https-transport-" + s3_object_key.encode()
    step("HTTPS put/get round-trip on port %s", ssl_port)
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
