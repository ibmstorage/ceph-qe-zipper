"""Bucket lifecycle configuration (plan lifecycle CRUD; expire is async/manual)."""

from __future__ import annotations

import pytest

from library.s3.client import delete_bucket_lifecycle, get_bucket_lifecycle, put_bucket_lifecycle
from tests.s3._support import skip_if_unsupported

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
    """Configure a simple expiration rule, read it back, then delete."""
    rules = [
        {
            "ID": "zypper-expire-prefix",
            "Filter": {"Prefix": "zypper-lc/"},
            "Status": "Enabled",
            "Expiration": {"Days": 1},
        }
    ]
    try:
        put_bucket_lifecycle(s3_client, s3_bucket_name, rules)
    except ClientError as exc:
        skip_if_unsupported(exc, feature="PutBucketLifecycleConfiguration")
    try:
        got = get_bucket_lifecycle(s3_client, s3_bucket_name)
        assert any(str(rule.get("ID")) == "zypper-expire-prefix" for rule in got)
    finally:
        try:
            delete_bucket_lifecycle(s3_client, s3_bucket_name)
        except ClientError as exc:
            skip_if_unsupported(exc, feature="DeleteBucketLifecycle")
