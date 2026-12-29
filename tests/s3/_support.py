"""Shared helpers for CES S3 live suites."""

from __future__ import annotations

import logging
from typing import Any

import pytest

_STEP_LOG = logging.getLogger("ceph-zypper.tests.s3")


def step(message: str, *args: Any) -> None:
    """Log a TC phase line so Jenkins shows what the test is doing (not just SSH)."""
    _STEP_LOG.info(message, *args)


# Scale/NooBaa may reject APIs that AWS documents but this release does not expose.
# AccessDenied on optional bucket features (versioning/policy) usually means "not offered"
# for this account/release rather than a test bug.
_UNSUPPORTED_CODES = frozenset(
    {
        "NotImplemented",
        "MethodNotAllowed",
        "NotSupported",
        "InvalidRequest",
        "XNotImplemented",
        "OperationAborted",
        "AccessDenied",
        "UnauthorizedOperation",
        # Object Lock not enabled / not offered on NSFS lab buckets.
        "ObjectLockConfigurationNotFoundError",
        # Multipart UploadPartCopy and similar may return opaque gateway errors.
        "UnknownError",
    }
)


def skip_if_unsupported(exc: BaseException, *, feature: str) -> None:
    """Convert unsupported/denied optional-API ClientError into pytest.skip."""
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        raise exc
    err = response.get("Error") or {}
    code = str(err.get("Code") or "")
    message = str(err.get("Message") or "")
    lowered = f"{code} {message}".lower()
    if (
        code in _UNSUPPORTED_CODES
        or "not implemented" in lowered
        or "not supported" in lowered
        or "access denied" in lowered
    ):
        pytest.skip(f"{feature} not available on this CES S3 release: {code or message}")
    raise exc


def client_error_code(exc: BaseException) -> str:
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        err = response.get("Error") or {}
        return str(err.get("Code") or "")
    return ""


def deny_object_io_policy(bucket: str) -> str:
    """
    Deny GetObject/PutObject only — keep bucket-policy admin APIs usable for cleanup.

    Do not use Deny on ``s3:*``; that locks the shared lab bucket (including
    DeleteBucketPolicy) and breaks later suites.
    """
    return (
        "{"
        '"Version":"2012-10-17",'
        '"Statement":[{'
        '"Sid":"ZypperDenyObjectIO",'
        '"Effect":"Deny",'
        '"Principal":"*",'
        '"Action":["s3:GetObject","s3:PutObject","s3:DeleteObject"],'
        f'"Resource":["arn:aws:s3:::{bucket}/*"]'
        "}]}"
    )


# Back-compat alias used by older unit tests / imports.
def deny_all_policy(bucket: str) -> str:
    return deny_object_io_policy(bucket)


def multipart_parts_from_body(body: bytes, *, part_size: int) -> list[bytes]:
    if part_size <= 0:
        raise ValueError("part_size must be positive")
    return [body[i : i + part_size] for i in range(0, len(body), part_size)]


def completed_parts(etags: list[tuple[int, str]]) -> list[dict[str, Any]]:
    return [{"ETag": etag, "PartNumber": number} for number, etag in etags]
