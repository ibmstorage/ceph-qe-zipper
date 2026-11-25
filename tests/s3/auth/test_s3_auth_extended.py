"""Extended S3 auth coverage (invalid secret, missing creds, isolation smoke).

Markers: ``auth``, ``security``, ``ces``, ``s3``, ``scale``.
TC range: S3-TC-042 … S3-TC-046 — see ``docs/s3-test-cases.md``.
"""

from __future__ import annotations

import pytest

from framework.fixtures.s3_io import (
    delete_object,
    get_object_bytes,
    list_buckets,
    put_object_bytes,
    s3_endpoint_urls,
)
from library.s3.client import S3ClientConfig, build_s3_client
from tests.s3._support import step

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
    """S3-TC-042: Invalid secret key is rejected.

    Objective: Wrong secret cannot authenticate ListBuckets.
    Prerequisites: Common live S3; real access key paired with bogus secret.
    Validates: ListBuckets raises ``ClientError``.
    Acceptance: Auth failure for bad secret.
    """
    access, _secret = s3_credentials
    endpoint = s3_endpoint_urls(ces_addresses, s3_port, scheme=s3_scheme)[0]
    step("Build client with invalid secret key")
    bad = build_s3_client(
        S3ClientConfig(
            endpoint_url=endpoint,
            access_key=access,
            secret_key="INVALIDSECRETKEY000000000000000000000",
            verify_ssl=not s3_scheme.startswith("https"),
        )
    )
    step("Expect ListBuckets with invalid secret to fail")
    with pytest.raises(ClientError):
        list_buckets(bad)


def test_missing_credentials(
    ces_addresses: tuple[str, ...],
    s3_port: int,
    s3_scheme: str,
) -> None:
    """S3-TC-043: Empty credentials are rejected.

    Objective: Anonymous / empty keys cannot ListBuckets.
    Prerequisites: Common live S3 endpoint reachable.
    Validates: ListBuckets raises ``ClientError``.
    Acceptance: No successful anonymous list.
    """
    endpoint = s3_endpoint_urls(ces_addresses, s3_port, scheme=s3_scheme)[0]
    step("Build client with empty credentials")
    anon = build_s3_client(
        S3ClientConfig(
            endpoint_url=endpoint,
            access_key="",
            secret_key="",
            verify_ssl=not s3_scheme.startswith("https"),
        )
    )
    step("Expect ListBuckets with empty credentials to fail")
    with pytest.raises(ClientError):
        list_buckets(anon)


def test_tampered_signature_rejected(
    ces_addresses: tuple[str, ...],
    s3_port: int,
    s3_scheme: str,
    s3_credentials: tuple[str, str],
) -> None:
    """S3-TC-044: Tampered secret (invalid SigV4) is rejected.

    Objective: Slightly corrupted secret fails signature check.
    Prerequisites: Common live S3; deploy credentials available to mutate.
    Validates: ListBuckets raises ``ClientError``.
    Acceptance: Auth failure without looking like a missing-key case.
    """
    access, secret = s3_credentials
    flipped = secret[:-1] + ("A" if secret[-1] != "A" else "B")
    endpoint = s3_endpoint_urls(ces_addresses, s3_port, scheme=s3_scheme)[0]
    step("Build client with tampered secret")
    bad = build_s3_client(
        S3ClientConfig(
            endpoint_url=endpoint,
            access_key=access,
            secret_key=flipped,
            verify_ssl=not s3_scheme.startswith("https"),
        )
    )
    step("Expect ListBuckets with bad signature to fail")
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
    """S3-TC-045: Non-owner / invalid principal cannot write primary bucket.

    Objective: Foreign access key is denied PutObject on the deploy bucket (smoke).
    Prerequisites: Common live S3; deploy bucket name known.
    Validates: PutObject raises ``ClientError``.
    Acceptance: Write denied (deep multi-account isolation is S3-TC-052).
    """
    _access, secret = s3_credentials
    endpoint = s3_endpoint_urls(ces_addresses, s3_port, scheme=s3_scheme)[0]
    step("Build client with foreign access key")
    foreign = build_s3_client(
        S3ClientConfig(
            endpoint_url=endpoint,
            access_key="FOREIGNACCESSKEY00",
            secret_key=secret,
            verify_ssl=not s3_scheme.startswith("https"),
        )
    )
    step("Expect PutObject on primary bucket to fail")
    with pytest.raises(ClientError):
        put_object_bytes(foreign, s3_bucket_name, s3_object_key, b"nope")


def test_authorized_write_still_works(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-046: Authorized account can still write after deny cases.

    Objective: Owner credentials remain usable (pairs with S3-TC-041…045).
    Prerequisites: Common live S3; deploy client fixture.
    Validates: GET body equals the bytes that were put.
    Acceptance: Round-trip matches; object deleted in finally.
    """
    body = b"ok-write"
    step("Put object with owner credentials")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)
    try:
        step("Confirm GET body matches put")
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == body
    finally:
        step("Cleanup: delete object")
        delete_object(s3_client, s3_bucket_name, s3_object_key)
