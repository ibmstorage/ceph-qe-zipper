"""Bucket lifecycle configuration CRUD (expire wait is out of scope).

Markers: ``lifecycle``, ``tier1``, ``ces``, ``s3``, ``scale``.
TC: S3-TC-120 — see ``docs/s3-test-cases.md``.
"""

from __future__ import annotations

import pytest

from library.s3.client import delete_bucket_lifecycle, get_bucket_lifecycle, put_bucket_lifecycle
from tests.s3._support import skip_if_unsupported, step

pytest.importorskip("botocore")
from botocore.exceptions import ClientError  # noqa: E402

pytestmark = [
    pytest.mark.lifecycle,
    pytest.mark.ces,
    pytest.mark.s3,
    pytest.mark.scale,
    pytest.mark.tier1,
]


def test_lifecycle_put_get_delete(s3_client, s3_bucket_name: str) -> None:
    """S3-TC-120: Lifecycle rule put / get / delete.

    Objective: Bucket lifecycle configuration CRUD for a simple expiration rule.
    Prerequisites: Common live S3; PutBucketLifecycleConfiguration supported (else skip).
    Validates: Get returns rule ID ``zypper-expire-prefix``; delete succeeds.
    Acceptance: CRUD complete; does not wait for actual object expiry.
    """
    rules = [
        {
            "ID": "zypper-expire-prefix",
            "Filter": {"Prefix": "zypper-lc/"},
            "Status": "Enabled",
            "Expiration": {"Days": 1},
        }
    ]
    step("Put lifecycle expiration rule")
    try:
        put_bucket_lifecycle(s3_client, s3_bucket_name, rules)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="PutBucketLifecycleConfiguration")
    try:
        step("Confirm lifecycle GET returns rule id")
        got = get_bucket_lifecycle(s3_client, s3_bucket_name)
        assert any(str(rule.get("ID")) == "zypper-expire-prefix" for rule in got)
    finally:
        step("Cleanup: delete bucket lifecycle")
        try:
            delete_bucket_lifecycle(s3_client, s3_bucket_name)
        except ClientError as exc:
            skip_if_unsupported(exc, feature="DeleteBucketLifecycle")
