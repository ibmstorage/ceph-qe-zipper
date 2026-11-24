"""Customer-like CES S3 end-to-end scenarios.

Markers: ``e2e``, ``ces``, ``s3``, ``scale`` (isolation smoke also ``auth``).
TC range: S3-TC-020 … S3-TC-021 — see ``docs/s3-test-cases.md``.
"""

from __future__ import annotations

import pytest

from framework.fixtures.s3_io import (
    delete_object,
    get_object_bytes,
    list_objects,
    put_object_bytes,
    sha256_bytes,
)
from tests.s3._support import step

pytestmark = [pytest.mark.e2e, pytest.mark.ces, pytest.mark.s3, pytest.mark.scale]


def test_e2e_app_object_store_happy_path(
    s3_client,
    s3_bucket_name: str,
    s3_account_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-020: App object-store happy path.

    Objective: Deploy account/bucket supports a customer-like put → verify → list → delete flow.
    Prerequisites: Common live S3; deploy ``s3_account_name`` non-empty.
    Validates: SHA-256 match; key listed under ``e2e/app/`` then absent after delete.
    Acceptance: All asserts pass; key removed from prefix listing.
    """
    step("Confirm deploy account name is set")
    assert s3_account_name
    key = f"e2e/app/{s3_object_key}"
    body = b"customer-dataset-" + b"\x00\xff" * 1024
    digest = sha256_bytes(body)
    step("Put customer dataset")
    put_object_bytes(s3_client, s3_bucket_name, key, body)
    try:
        step("Confirm SHA-256 and key listed under e2e/app/")
        assert sha256_bytes(get_object_bytes(s3_client, s3_bucket_name, key)) == digest
        assert key in list_objects(s3_client, s3_bucket_name, prefix="e2e/app/")
    finally:
        step("Cleanup: delete object and confirm absent from list")
        delete_object(s3_client, s3_bucket_name, key)
        assert key not in list_objects(s3_client, s3_bucket_name, prefix="e2e/app/")


@pytest.mark.auth
def test_e2e_multi_account_isolation_smoke(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-021: Primary tenant can use its own bucket (smoke).

    Objective: Primary deploy account reads/writes its bucket (deep isolation is S3-TC-052).
    Prerequisites: Common live S3.
    Validates: GET == PUT body under ``e2e/tenant/``.
    Acceptance: Round-trip succeeds; object deleted in finally.
    """
    key = f"e2e/tenant/{s3_object_key}"
    step("Put tenant object")
    put_object_bytes(s3_client, s3_bucket_name, key, b"tenant-a")
    try:
        step("Confirm GET body matches put")
        assert get_object_bytes(s3_client, s3_bucket_name, key) == b"tenant-a"
    finally:
        step("Cleanup: delete tenant object")
        delete_object(s3_client, s3_bucket_name, key)
