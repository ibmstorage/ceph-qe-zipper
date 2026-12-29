"""Map CES S3 fixtures onto Zipper/ZGW so shared suites hit the GPFS-client endpoint.

Used by ``tests/s3/zipper_*`` packages. Overrides ``require_s3`` / ``s3_manifest`` /
``ces_addresses`` so suites that build clients from CES helpers still target ZGW.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest


@pytest.fixture(scope="session")
def require_s3() -> None:
    """Zipper suites do not need CES ``s3`` in run.yaml protocols."""
    return None


@pytest.fixture(scope="session")
def s3_manifest(zipper_info: dict[str, Any], require_s3: None) -> dict[str, Any]:
    del require_s3
    bucket = str(zipper_info.get("bucket_name") or "zgw-testid")
    account = str(zipper_info.get("account_name") or "testid")
    gpfs_root = str(zipper_info.get("gpfs_root") or "").rstrip("/")
    # NSFS object data lives under gpfs_root/root/<bucket>/… (GPFS_ROOT vs NSFS_BASE).
    nsfs_base = f"{gpfs_root}/root" if gpfs_root else ""
    bucket_fs = f"{nsfs_base}/{bucket}" if nsfs_base else ""
    return {
        "account_name": account,
        "bucket_name": bucket,
        "access_key": str(zipper_info.get("access_key") or ""),
        "secret_key": str(zipper_info.get("secret_key") or ""),
        "scheme": "http",
        "allow_http": True,
        "port": int(zipper_info.get("port") or 8000),
        "bucket_fs_path": bucket_fs,
        "buckets_path": nsfs_base,
        "uid": 70101,
        "gid": 70101,
    }


@pytest.fixture(scope="session")
def ces_addresses(zipper_info: dict[str, Any]) -> tuple[str, ...]:
    """Auth/security helpers iterate 'CES' IPs — point them at the Zipper host."""
    host = str(zipper_info.get("host") or "").strip()
    if not host:
        pytest.skip("run manifest zipper.host is empty")
    return (host,)


@pytest.fixture(scope="session")
def s3_scheme(s3_manifest: dict[str, Any]) -> str:
    return "http"


@pytest.fixture(scope="session")
def s3_port(s3_manifest: dict[str, Any], s3_scheme: str) -> int:
    del s3_scheme
    try:
        return int(s3_manifest.get("port") or 8000)
    except (TypeError, ValueError):
        return 8000


@pytest.fixture(scope="session")
def s3_credentials(zipper_credentials: tuple[str, str]) -> tuple[str, str]:
    return zipper_credentials


@pytest.fixture(scope="session")
def s3_bucket_name(ensure_zipper_bucket: str) -> str:
    return ensure_zipper_bucket


@pytest.fixture(scope="session")
def s3_account_name(s3_manifest: dict[str, Any]) -> str:
    return str(s3_manifest["account_name"])


@pytest.fixture(scope="session")
def s3_bucket_fs_path(s3_manifest: dict[str, Any]) -> str:
    path = str(s3_manifest.get("bucket_fs_path") or "").strip()
    if not path.startswith("/"):
        pytest.skip("zipper gpfs_root/bucket path unavailable for POSIX multiprotocol")
    return path


@pytest.fixture(scope="session")
def s3_client(zipper_s3_client: Any, ensure_zipper_bucket: str) -> Any:
    del ensure_zipper_bucket
    return zipper_s3_client


@pytest.fixture
def s3_object_key() -> str:
    return f"zgw/{uuid.uuid4().hex}"
