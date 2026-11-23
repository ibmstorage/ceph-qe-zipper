"""Customer-like CES S3 end-to-end scenarios."""

from __future__ import annotations

import pytest

from framework.fixtures.s3_io import (
    delete_object,
    get_object_bytes,
    list_objects,
    put_object_bytes,
    sha256_bytes,
)

pytestmark = [pytest.mark.e2e, pytest.mark.ces, pytest.mark.s3, pytest.mark.scale]


def test_e2e_app_object_store_happy_path(
    s3_client,
    s3_bucket_name: str,
    s3_account_name: str,
    s3_object_key: str,
) -> None:
    """Account+bucket from deploy → put dataset → get+hash → list → delete."""
    assert s3_account_name
    key = f"e2e/app/{s3_object_key}"
    body = b"customer-dataset-" + b"\x00\xff" * 1024
    digest = sha256_bytes(body)
    put_object_bytes(s3_client, s3_bucket_name, key, body)
    try:
        assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, key)) == digest
        assert key in list_objects(s3_client, s3_bucket_name, prefix="e2e/app/")
    finally:
        delete_object(s3_client, s3_bucket_name, key)
        assert key not in list_objects(s3_client, s3_bucket_name, prefix="e2e/app/")


@pytest.mark.auth
def test_e2e_multi_account_isolation_smoke(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """Primary account can use its bucket (isolation deep-dive lives in accounts suite)."""
    key = f"e2e/tenant/{s3_object_key}"
    put_object_bytes(s3_client, s3_bucket_name, key, b"tenant-a")
    try:
        assert get_object_bytes(s3_client, s3_bucket_name, key) == b"tenant-a"
    finally:
        delete_object(s3_client, s3_bucket_name, key)
