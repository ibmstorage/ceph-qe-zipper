"""Fixtures for CES S3 (NooBaa) API IO against a live cluster."""

from __future__ import annotations

import logging
import uuid
from typing import Any

import pytest

from constants.defaults import S3_ACCOUNT_GID, S3_ACCOUNT_UID, S3_DEFAULT_PORT, S3_DEFAULT_SSL_PORT
from helpers.ssh import CommandRunner
from library.s3.client import (
    S3ClientConfig,
    build_s3_client,
    copy_object,
    create_bucket,
    delete_bucket,
    delete_object,
    delete_objects,
    get_object_bytes,
    head_bucket,
    head_object,
    list_buckets,
    list_objects,
    list_objects_delimited,
    put_object_bytes,
    sha256_bytes,
)
from library.scale.mms3 import MmS3, parse_mms3_access_secret
from library.scale.paths import resolve_mm_binary
from workflows.scale.ces_s3_setup import ensure_s3_fs_paths, recreate_deploy_s3_bucket

logger = logging.getLogger(__name__)


def s3_endpoint_urls(
    ces_addresses: tuple[str, ...] | list[str],
    port: int,
    *,
    scheme: str = "http",
) -> list[str]:
    """Build CES S3 endpoint URLs. Scheme is http (ALLOW_HTTP) or https (default Scale)."""
    proto = "https" if str(scheme).lower().startswith("https") else "http"
    return [f"{proto}://{ip}:{port}" for ip in ces_addresses if ip]


def fetch_s3_account_keys(
    runner: CommandRunner,
    host: str,
    account_name: str,
) -> tuple[str, str]:
    """Load access/secret for an account via ``mms3 account list`` (not from run.yaml)."""
    mms3_bin = resolve_mm_binary(runner, host, "mms3")
    listed = MmS3(runner, host, binary=mms3_bin).account_list(account_name)
    keys = parse_mms3_access_secret(listed, account_name=account_name)
    return keys.access_key, keys.secret_key


def build_s3_client_with_ces_fallback(
    *,
    ces_addresses: tuple[str, ...] | list[str],
    port: int,
    access_key: str,
    secret_key: str,
    scheme: str = "http",
) -> tuple[Any, str]:
    """Try each CES IP until ``list_buckets`` succeeds. Returns (client, endpoint_url)."""
    errors: list[str] = []
    # HTTPS lab endpoints usually use Scale/NooBaa self-signed certs.
    verify_ssl = not str(scheme).lower().startswith("https")
    for endpoint in s3_endpoint_urls(ces_addresses, port, scheme=scheme):
        client = build_s3_client(
            S3ClientConfig(
                endpoint_url=endpoint,
                access_key=access_key,
                secret_key=secret_key,
                verify_ssl=verify_ssl,
            )
        )
        try:
            list_buckets(client)
            logger.info("CES S3 endpoint OK: %s", endpoint)
            return client, endpoint
        except Exception as exc:  # noqa: BLE001 - probe next CES IP
            errors.append(f"{endpoint}: {exc}")
            logger.warning("CES S3 endpoint failed %s: %s", endpoint, exc)
    raise RuntimeError(
        "CES S3 unreachable on all endpoints. Last errors: " + " | ".join(errors[-3:])
    )


@pytest.fixture(scope="session")
def require_s3(configured_protocols: tuple[str, ...]) -> None:
    if "s3" not in configured_protocols:
        pytest.skip("s3 not in run manifest protocols")


@pytest.fixture(scope="session")
def s3_manifest(run_manifest: dict[str, Any], require_s3: None) -> dict[str, Any]:
    raw = run_manifest.get("s3")
    if not isinstance(raw, dict) or not raw.get("account_name") or not raw.get("bucket_name"):
        pytest.skip("run manifest missing s3 account/bucket metadata (redeploy with s3 enabled)")
    return raw


@pytest.fixture(scope="session")
def s3_scheme(s3_manifest: dict[str, Any]) -> str:
    """http when ALLOW_HTTP=true; https otherwise (Scale default)."""
    if "scheme" in s3_manifest:
        return "https" if str(s3_manifest["scheme"]).lower().startswith("https") else "http"
    allow = s3_manifest.get("allow_http")
    if allow is False or str(allow).lower() in {"false", "0", "no"}:
        return "https"
    if allow is True or str(allow).lower() in {"true", "1", "yes"}:
        return "http"
    # Legacy manifests without allow_http assumed HTTP lab clients.
    return "http"


@pytest.fixture(scope="session")
def s3_port(s3_manifest: dict[str, Any], s3_scheme: str) -> int:
    try:
        if s3_scheme == "https":
            return int(
                s3_manifest.get("ssl_port") or s3_manifest.get("port") or S3_DEFAULT_SSL_PORT
            )
        return int(s3_manifest.get("port") or S3_DEFAULT_PORT)
    except (TypeError, ValueError):
        return S3_DEFAULT_SSL_PORT if s3_scheme == "https" else S3_DEFAULT_PORT


@pytest.fixture(scope="session")
def s3_bucket_name(s3_manifest: dict[str, Any]) -> str:
    return str(s3_manifest["bucket_name"])


@pytest.fixture(scope="session")
def s3_account_name(s3_manifest: dict[str, Any]) -> str:
    return str(s3_manifest["account_name"])


@pytest.fixture(scope="session")
def s3_bucket_fs_path(s3_manifest: dict[str, Any]) -> str:
    path = str(s3_manifest.get("bucket_fs_path") or "").strip()
    if not path.startswith("/"):
        pytest.skip("run manifest s3.bucket_fs_path missing")
    return path


@pytest.fixture(scope="session")
def ensure_s3_bucket_writable(
    require_s3: None,
    s3_manifest: dict[str, Any],
    s3_bucket_fs_path: str,
    admin_private_ip: str,
    ssh_runner: CommandRunner,
) -> None:
    """
    NSFS PutObject uses the account uid/gid against the bucket directory.

    Older deploys left dirs root-owned → AccessDenied on write while List/Head
    still work. Re-apply ownership at session start so live suites do not need
    a full redeploy after the setup fix landed.
    """
    uid = int(s3_manifest.get("uid") or S3_ACCOUNT_UID)
    gid = int(s3_manifest.get("gid") or S3_ACCOUNT_GID)
    buckets_path = str(s3_manifest.get("buckets_path") or "").strip()
    if not buckets_path.startswith("/"):
        buckets_path = s3_bucket_fs_path.rsplit("/", 1)[0]
    logger.info(
        "CES S3 ensuring FS ownership uid=%s gid=%s path=%s",
        uid,
        gid,
        s3_bucket_fs_path,
    )
    ensure_s3_fs_paths(
        ssh_runner,
        admin_private_ip,
        buckets_path,
        s3_bucket_fs_path,
        uid=uid,
        gid=gid,
    )
    listing = ssh_runner.run(
        admin_private_ip,
        ["ls", "-ld", buckets_path, s3_bucket_fs_path],
    )
    logger.info("CES S3 bucket path modes:\n%s", listing.strip())


@pytest.fixture(scope="session")
def s3_credentials(
    require_s3: None,
    ensure_s3_bucket_writable: None,
    s3_account_name: str,
    admin_private_ip: str,
    ssh_runner: CommandRunner,
) -> tuple[str, str]:
    return fetch_s3_account_keys(ssh_runner, admin_private_ip, s3_account_name)


def _probe_bucket_put(client: Any, bucket: str) -> None:
    """Raise ClientError if PutObject is denied on the shared lab bucket."""
    key = f"zypper/.write-probe-{uuid.uuid4().hex}"
    put_object_bytes(client, bucket, key, b"zypper-write-probe")
    delete_object(client, bucket, key)


@pytest.fixture(scope="session")
def ensure_s3_bucket_api_writable(
    require_s3: None,
    ensure_s3_bucket_writable: None,
    s3_credentials: tuple[str, str],
    s3_manifest: dict[str, Any],
    s3_bucket_name: str,
    s3_account_name: str,
    s3_bucket_fs_path: str,
    ces_addresses: tuple[str, ...],
    s3_port: int,
    s3_scheme: str,
    admin_private_ip: str,
    ssh_runner: CommandRunner,
) -> None:
    """
    Confirm PutObject works; clear a sticky Deny ``s3:*`` by recreating the bucket.

    ListBuckets can succeed while Head/Put/DeleteBucketPolicy are AccessDenied after
    an old policy test locked the shared ``zypper-test`` bucket.
    """
    pytest.importorskip("botocore")
    from botocore.exceptions import ClientError

    access_key, secret_key = s3_credentials
    client, _endpoint = build_s3_client_with_ces_fallback(
        ces_addresses=ces_addresses,
        port=s3_port,
        access_key=access_key,
        secret_key=secret_key,
        scheme=s3_scheme,
    )
    try:
        _probe_bucket_put(client, s3_bucket_name)
        return
    except ClientError as exc:
        code = (exc.response or {}).get("Error", {}).get("Code", "")
        logger.warning(
            "CES S3 PutObject probe failed on %s (%s); attempting policy clear / recreate",
            s3_bucket_name,
            code or exc,
        )
    try:
        from library.s3.client import delete_bucket_policy

        delete_bucket_policy(client, s3_bucket_name)
        _probe_bucket_put(client, s3_bucket_name)
        logger.info("CES S3 bucket %s writable after DeleteBucketPolicy", s3_bucket_name)
        return
    except ClientError:
        pass

    uid = int(s3_manifest.get("uid") or S3_ACCOUNT_UID)
    gid = int(s3_manifest.get("gid") or S3_ACCOUNT_GID)
    buckets_path = str(s3_manifest.get("buckets_path") or "").strip()
    if not buckets_path.startswith("/"):
        buckets_path = s3_bucket_fs_path.rsplit("/", 1)[0]
    recreate_deploy_s3_bucket(
        ssh_runner,
        admin_private_ip,
        account_name=s3_account_name,
        bucket_name=s3_bucket_name,
        buckets_path=buckets_path,
        bucket_fs_path=s3_bucket_fs_path,
        uid=uid,
        gid=gid,
    )
    # New client after recreate (endpoint cache / policy cache).
    client, _endpoint = build_s3_client_with_ces_fallback(
        ces_addresses=ces_addresses,
        port=s3_port,
        access_key=access_key,
        secret_key=secret_key,
        scheme=s3_scheme,
    )
    try:
        _probe_bucket_put(client, s3_bucket_name)
    except ClientError as exc:
        raise RuntimeError(
            f"CES S3 bucket {s3_bucket_name} still not writable after recreate: {exc}. "
            "Redeploy ces_s3_setup or ask Scale admin to clear the bucket policy."
        ) from exc
    logger.info("CES S3 bucket %s writable after recreate", s3_bucket_name)


@pytest.fixture(scope="session")
def s3_client(
    require_s3: None,
    ensure_s3_bucket_api_writable: None,
    ces_addresses: tuple[str, ...],
    s3_port: int,
    s3_scheme: str,
    s3_credentials: tuple[str, str],
) -> Any:
    access_key, secret_key = s3_credentials
    client, _endpoint = build_s3_client_with_ces_fallback(
        ces_addresses=ces_addresses,
        port=s3_port,
        access_key=access_key,
        secret_key=secret_key,
        scheme=s3_scheme,
    )
    return client


@pytest.fixture
def s3_object_key() -> str:
    return f"zypper/{uuid.uuid4().hex}"


# Re-export helpers for tests (thin wrappers stay in library).
__all__ = [
    "build_s3_client_with_ces_fallback",
    "copy_object",
    "create_bucket",
    "delete_bucket",
    "delete_object",
    "delete_objects",
    "fetch_s3_account_keys",
    "get_object_bytes",
    "head_bucket",
    "head_object",
    "list_buckets",
    "list_objects",
    "list_objects_delimited",
    "put_object_bytes",
    "s3_endpoint_urls",
    "sha256_bytes",
]
