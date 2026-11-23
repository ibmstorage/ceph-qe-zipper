"""P0 CES S3 authentication basics."""

from __future__ import annotations

import pytest

from framework.fixtures.s3_io import delete_object, list_buckets, put_object_bytes, s3_endpoint_urls
from library.s3.client import S3ClientConfig, build_s3_client

pytest.importorskip("botocore")
from botocore.exceptions import ClientError  # noqa: E402

pytestmark = [pytest.mark.auth, pytest.mark.ces, pytest.mark.s3, pytest.mark.scale]


def test_valid_credentials(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"ok")
    try:
        assert s3_object_key
    finally:
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_invalid_access_key(
    ces_addresses: tuple[str, ...],
    s3_port: int,
    s3_credentials: tuple[str, str],
) -> None:
    _access, secret = s3_credentials
    endpoint = s3_endpoint_urls(ces_addresses, s3_port)[0]
    bad = build_s3_client(
        S3ClientConfig(
            endpoint_url=endpoint,
            access_key="INVALIDACCESSKEY000",
            secret_key=secret,
        )
    )
    with pytest.raises(ClientError):
        list_buckets(bad)
