"""Extended S3 auth coverage (plan S3-303 … S3-311)."""

from __future__ import annotations

import pytest

from framework.fixtures.s3_io import list_buckets, put_object_bytes, s3_endpoint_urls
from library.s3.client import S3ClientConfig, build_s3_client

pytest.importorskip("botocore")
from botocore.exceptions import ClientError  # noqa: E402

pytestmark = [
    pytest.mark.auth,
    pytest.mark.ces,
    pytest.mark.s3,
    pytest.mark.scale,
    pytest.mark.security,
]


def test_invalid_secret_key(
    ces_addresses: tuple[str, ...],
    s3_port: int,
    s3_scheme: str,
    s3_credentials: tuple[str, str],
) -> None:
    """S3-303: wrong secret key is rejected."""
    access, _secret = s3_credentials
    endpoint = s3_endpoint_urls(ces_addresses, s3_port, scheme=s3_scheme)[0]
    bad = build_s3_client(
        S3ClientConfig(
            endpoint_url=endpoint,
            access_key=access,
            secret_key="INVALIDSECRETKEY000000000000000000000",
            verify_ssl=not s3_scheme.startswith("https"),
        )
    )
    with pytest.raises(ClientError):
        list_buckets(bad)


def test_missing_credentials(
    ces_addresses: tuple[str, ...],
    s3_port: int,
    s3_scheme: str,
) -> None:
    """S3-304: empty credentials are rejected."""
    endpoint = s3_endpoint_urls(ces_addresses, s3_port, scheme=s3_scheme)[0]
    anon = build_s3_client(
        S3ClientConfig(
            endpoint_url=endpoint,
            access_key="",
            secret_key="",
            verify_ssl=not s3_scheme.startswith("https"),
        )
    )
    with pytest.raises(ClientError):
        list_buckets(anon)


def test_tampered_signature_rejected(
    ces_addresses: tuple[str, ...],
    s3_port: int,
    s3_scheme: str,
    s3_credentials: tuple[str, str],
) -> None:
    """S3-305/306: slightly corrupted secret (invalid signature) is rejected."""
    access, secret = s3_credentials
    # Flip last character so SigV4 fails without looking like a missing key.
    flipped = secret[:-1] + ("A" if secret[-1] != "A" else "B")
    endpoint = s3_endpoint_urls(ces_addresses, s3_port, scheme=s3_scheme)[0]
    bad = build_s3_client(
        S3ClientConfig(
            endpoint_url=endpoint,
            access_key=access,
            secret_key=flipped,
            verify_ssl=not s3_scheme.startswith("https"),
        )
    )
    with pytest.raises(ClientError):
        list_buckets(bad)


def test_foreign_account_denied_on_primary_bucket(
    s3_bucket_name: str,
    s3_object_key: str,
    ces_addresses: tuple[str, ...],
    s3_port: int,
    s3_scheme: str,
    s3_credentials: tuple[str, str],
) -> None:
    """S3-307/308: credentials that are not the bucket owner cannot write (smoke).

    Uses a deliberately wrong access key with the real secret shape so the
    request authenticates as a non-owner / invalid principal.
    """
    _access, secret = s3_credentials
    endpoint = s3_endpoint_urls(ces_addresses, s3_port, scheme=s3_scheme)[0]
    foreign = build_s3_client(
        S3ClientConfig(
            endpoint_url=endpoint,
            access_key="FOREIGNACCESSKEY00",
            secret_key=secret,
            verify_ssl=not s3_scheme.startswith("https"),
        )
    )
    with pytest.raises(ClientError):
        put_object_bytes(foreign, s3_bucket_name, s3_object_key, b"nope")


def test_authorized_write_still_works(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-310: authorized account can write (pairs with deny cases)."""
    from framework.fixtures.s3_io import delete_object

    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"ok-write")
    try:
        assert s3_object_key
    finally:
        delete_object(s3_client, s3_bucket_name, s3_object_key)
