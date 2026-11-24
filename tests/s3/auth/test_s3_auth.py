"""P0 CES S3 authentication basics.

Markers: ``auth``, ``ces``, ``s3``, ``scale``.
TC range: S3-TC-040 … S3-TC-041 — see ``docs/s3-test-cases.md``.
Extended negatives live in ``test_s3_auth_extended.py``.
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

pytestmark = [pytest.mark.auth, pytest.mark.ces, pytest.mark.s3, pytest.mark.scale]


def test_valid_credentials(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    """S3-TC-040: Valid deploy credentials can PutObject.

    Objective: Deploy access/secret authenticate write IO.
    Prerequisites: Common live S3; writable deploy bucket.
    Validates: GET body equals the bytes that were put.
    Acceptance: Round-trip matches; object deleted in finally.
    """
    body = b"ok"
    step("Put object and confirm GET body matches")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)
    try:
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == body
    finally:
        step("Cleanup: delete object")
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_invalid_access_key(
    ces_addresses: tuple[str, ...],
    s3_port: int,
    s3_credentials: tuple[str, str],
) -> None:
    """S3-TC-041: Invalid access key is rejected.

    Objective: Wrong access key cannot ListBuckets.
    Prerequisites: Common live S3 endpoint; real secret unused with bogus access key.
    Validates: ListBuckets raises ``ClientError``.
    Acceptance: Auth failure (not a hang or empty success).
    """
    _access, secret = s3_credentials
    endpoint = s3_endpoint_urls(ces_addresses, s3_port)[0]
    step("Build client with invalid access key")
    bad = build_s3_client(
        S3ClientConfig(
            endpoint_url=endpoint,
            access_key="INVALIDACCESSKEY000",
            secret_key=secret,
        )
    )
    step("Expect ListBuckets with invalid access key to fail")
    with pytest.raises(ClientError):
        list_buckets(bad)
