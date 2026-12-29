"""Live Zipper / ZGW S3 fixtures (boto3 against protocol-node RGW NSFS)."""

from __future__ import annotations

import logging
from typing import Any

import pytest

from library.s3.client import S3ClientConfig, build_s3_client, create_bucket, head_bucket
from library.zgw.testid_defaults import TESTID_BUCKET, testid_access_key, testid_secret_key

logger = logging.getLogger(__name__)


@pytest.fixture(scope="session")
def zipper_endpoint(zipper_info: dict[str, Any]) -> str:
    endpoint = str(zipper_info.get("endpoint") or "").rstrip("/")
    if not endpoint:
        pytest.skip("run manifest zgw.endpoint is empty")
    return endpoint


@pytest.fixture(scope="session")
def zipper_https_endpoint(zipper_info: dict[str, Any]) -> str:
    endpoint = str(zipper_info.get("https_endpoint") or "").rstrip("/")
    if not endpoint:
        host = str(zipper_info.get("host") or "").strip()
        ssl_port = int(zipper_info.get("ssl_port") or 8443)
        if not host:
            pytest.skip("run manifest zgw.https_endpoint / host empty")
        endpoint = f"https://{host}:{ssl_port}"
    return endpoint


@pytest.fixture(scope="session")
def zipper_credentials(zipper_info: dict[str, Any]) -> tuple[str, str]:
    access = str(zipper_info.get("access_key") or testid_access_key())
    secret = str(zipper_info.get("secret_key") or testid_secret_key())
    return access, secret


@pytest.fixture(scope="session")
def zipper_bucket_name(zipper_info: dict[str, Any]) -> str:
    return str(zipper_info.get("bucket_name") or TESTID_BUCKET)


@pytest.fixture(scope="session")
def zipper_s3_client(
    zipper_endpoint: str,
    zipper_credentials: tuple[str, str],
) -> Any:
    pytest.importorskip("boto3")
    access_key, secret_key = zipper_credentials
    client = build_s3_client(
        S3ClientConfig(
            endpoint_url=zipper_endpoint,
            access_key=access_key,
            secret_key=secret_key,
            verify_ssl=False,
        )
    )
    client.list_buckets()
    logger.info("Zipper S3 endpoint OK: %s", zipper_endpoint)
    return client


@pytest.fixture(scope="session")
def zipper_https_s3_client(
    zipper_https_endpoint: str,
    zipper_credentials: tuple[str, str],
) -> Any:
    pytest.importorskip("boto3")
    from botocore.exceptions import BotoCoreError, ClientError, EndpointConnectionError

    access_key, secret_key = zipper_credentials
    client = build_s3_client(
        S3ClientConfig(
            endpoint_url=zipper_https_endpoint,
            access_key=access_key,
            secret_key=secret_key,
            verify_ssl=False,
        )
    )
    try:
        client.list_buckets()
    except (EndpointConnectionError, BotoCoreError, ClientError, OSError) as exc:
        pytest.skip(f"Zipper HTTPS endpoint unavailable ({zipper_https_endpoint}): {exc}")
    logger.info("Zipper HTTPS S3 endpoint OK: %s", zipper_https_endpoint)
    return client


@pytest.fixture(scope="session")
def ensure_zipper_bucket(
    zipper_s3_client: Any,
    zipper_bucket_name: str,
) -> str:
    """Ensure the fixture bucket exists (CreateBucket after testid identity bind)."""
    pytest.importorskip("botocore")
    from botocore.exceptions import ClientError

    try:
        head_bucket(zipper_s3_client, zipper_bucket_name)
        return zipper_bucket_name
    except ClientError:
        pass
    try:
        create_bucket(zipper_s3_client, zipper_bucket_name)
    except ClientError as exc:
        code = (exc.response or {}).get("Error", {}).get("Code", "")
        if code not in {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}:
            raise
    head_bucket(zipper_s3_client, zipper_bucket_name)
    return zipper_bucket_name
