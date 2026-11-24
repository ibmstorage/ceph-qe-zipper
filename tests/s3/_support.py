"""Shared helpers for CES S3 live suites."""

from __future__ import annotations

from typing import Any

import pytest

# Scale/NooBaa may reject APIs that AWS documents but this release does not expose.
_UNSUPPORTED_CODES = frozenset(
    {
        "NotImplemented",
        "MethodNotAllowed",
        "NotSupported",
        "InvalidRequest",
        "XNotImplemented",
        "OperationAborted",
    }
)


def skip_if_unsupported(exc: BaseException, *, feature: str) -> None:
    """Convert unsupported-API ClientError into pytest.skip; re-raise otherwise."""
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        raise exc
    err = response.get("Error") or {}
    code = str(err.get("Code") or "")
    message = str(err.get("Message") or "")
    lowered = f"{code} {message}".lower()
    if code in _UNSUPPORTED_CODES or "not implemented" in lowered or "not supported" in lowered:
        pytest.skip(f"{feature} not supported by this CES S3 release: {code or message}")
    raise exc


def client_error_code(exc: BaseException) -> str:
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        err = response.get("Error") or {}
        return str(err.get("Code") or "")
    return ""


def deny_all_policy(bucket: str) -> str:
    """Bucket policy that denies all principals (used to prove policy enforcement)."""
    return (
        "{"
        '"Version":"2012-10-17",'
        '"Statement":[{'
        '"Sid":"ZypperDenyAll",'
        '"Effect":"Deny",'
        '"Principal":"*",'
        '"Action":"s3:*",'
        f'"Resource":["arn:aws:s3:::{bucket}","arn:aws:s3:::{bucket}/*"]'
        "}]}"
    )


def multipart_parts_from_body(body: bytes, *, part_size: int) -> list[bytes]:
    if part_size <= 0:
        raise ValueError("part_size must be positive")
    return [body[i : i + part_size] for i in range(0, len(body), part_size)]


def completed_parts(etags: list[tuple[int, str]]) -> list[dict[str, Any]]:
    return [{"ETag": etag, "PartNumber": number} for number, etag in etags]
