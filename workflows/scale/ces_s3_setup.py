"""Bootstrap CES S3 account + bucket after toolkit deploy (NooBaa on CES)."""

from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass
from typing import Any

from constants.defaults import (
    S3_ACCOUNT_GID,
    S3_ACCOUNT_NAME,
    S3_ACCOUNT_UID,
    S3_BUCKET_NAME,
    S3_BUCKETS_SUBDIR,
    S3_DEFAULT_PORT,
    S3_DEFAULT_SSL_PORT,
)
from framework.context.models import ClusterSpec
from helpers.ssh import CommandRunner
from library.scale.mms3 import MmS3, parse_mms3_access_secret
from library.scale.paths import resolve_mm_binary

logger = logging.getLogger(__name__)

_CFG_LINE = re.compile(
    r"^\s*(?P<key>[A-Za-z0-9_]+)\s*:\s*(?P<value>\S.*?)\s*$",
)


@dataclass(frozen=True)
class CesS3Config:
    allow_http: bool
    endpoint_port: int
    endpoint_ssl_port: int

    @property
    def scheme(self) -> str:
        return "http" if self.allow_http else "https"

    @property
    def client_port(self) -> int:
        return self.endpoint_port if self.allow_http else self.endpoint_ssl_port


@dataclass(frozen=True)
class CesS3SetupResult:
    account_name: str
    bucket_name: str
    buckets_path: str
    bucket_fs_path: str
    port: int
    ssl_port: int
    allow_http: bool
    scheme: str
    uid: int
    gid: int

    def to_manifest(self) -> dict[str, Any]:
        """Non-secret metadata for run.yaml (keys fetched later via mms3 list)."""
        return asdict(self)


def parse_s3_config(
    config_list_output: str,
    *,
    default_port: int = S3_DEFAULT_PORT,
    default_ssl_port: int = S3_DEFAULT_SSL_PORT,
) -> CesS3Config:
    """Parse ``mms3 config list`` for ALLOW_HTTP and endpoint ports."""
    values: dict[str, str] = {}
    for line in (config_list_output or "").splitlines():
        match = _CFG_LINE.match(line.strip())
        if match:
            values[match.group("key").upper()] = match.group("value").strip()
    allow_raw = values.get("ALLOW_HTTP", "false").lower()
    allow_http = allow_raw in {"true", "1", "yes"}
    try:
        endpoint_port = int(values.get("ENDPOINT_PORT") or default_port)
    except ValueError:
        endpoint_port = default_port
    try:
        endpoint_ssl_port = int(values.get("ENDPOINT_SSL_PORT") or default_ssl_port)
    except ValueError:
        endpoint_ssl_port = default_ssl_port
    return CesS3Config(
        allow_http=allow_http,
        endpoint_port=endpoint_port,
        endpoint_ssl_port=endpoint_ssl_port,
    )


def parse_s3_port(config_list_output: str, *, default: int = S3_DEFAULT_PORT) -> int:
    """Return the client port (HTTP or SSL) from ``mms3 config list``."""
    return parse_s3_config(config_list_output, default_port=default).client_port


def account_exists(list_output: str, account_name: str) -> bool:
    """True when ``mms3 account list`` shows a table row for ``account_name``.

    Do not match error text such as
    ``Failed to list account zyp-acc-…. Error: Account does not exist``.
    """
    name = (account_name or "").strip()
    if not name:
        return False
    for line in (list_output or "").splitlines():
        stripped = line.strip()
        if not stripped or stripped.lower().startswith("failed "):
            continue
        if stripped.lower().startswith(("name", "------", "----")):
            continue
        # Row form: Name  New Buckets Path  Uid  Gid  …
        first = stripped.split()[0]
        if first == name:
            return True
    return False


def bucket_exists(list_output: str, bucket_name: str) -> bool:
    """True when ``mms3 bucket list`` shows a table row for ``bucket_name``."""
    name = (bucket_name or "").strip()
    if not name:
        return False
    for line in (list_output or "").splitlines():
        stripped = line.strip()
        if not stripped or stripped.lower().startswith("failed "):
            continue
        if stripped.lower().startswith(("name", "------", "----")):
            continue
        first = stripped.split()[0]
        if first == name:
            return True
    return False


# Ephemeral live-suite trees only — never the deploy account root ``…/s3``.
_EPHEMERAL_S3_MARKERS = ("/s3-acc/", "/s3-scale/", "/s3-iso-")


def is_ephemeral_s3_path(path: str) -> bool:
    """True when ``path`` is under a UUID-scoped test tree (safe to rm -rf)."""
    normalized = (path or "").rstrip("/")
    if len(normalized) < 16 or not normalized.startswith("/"):
        return False
    return any(
        marker in normalized + "/" or marker in normalized for marker in _EPHEMERAL_S3_MARKERS
    )


def remove_ephemeral_s3_tree(runner: CommandRunner, host: str, path: str) -> None:
    """
    Best-effort ``rm -rf`` for a test-owned FS tree after account/bucket delete.

    Refuses deploy roots (``…/s3``, ``…/s3/zypper-test``) so suites cannot wipe
    the shared lab bucket path.
    """
    target = (path or "").rstrip("/")
    if not is_ephemeral_s3_path(target):
        raise ValueError(
            f"refusing to remove non-ephemeral S3 path {path!r} "
            f"(expected one of {_EPHEMERAL_S3_MARKERS})"
        )
    runner.run(host, ["rm", "-rf", "--", target])
    logger.info("Removed ephemeral CES S3 tree %s", target)


def ensure_fresh_ephemeral_s3_path(runner: CommandRunner, host: str, path: str) -> None:
    """
    Make ``path`` absent so ``mms3 account|bucket create`` owns mkdir + chown.

    Pre-creating the leaf causes mms3 to log
    ``Note: The directory '…' already exists. Skipping update of ownership…``
    and skip its permission pass. Parent dirs under the GPFS mount (e.g.
    ``…/s3-acc``, ``…/s3-scale/<run>``) must still exist — mms3 does not create
    deep parents and fails with ``Failed to create account directory``.
    """
    remove_ephemeral_s3_tree(runner, host, path)
    parent = path.rstrip("/").rsplit("/", 1)[0]
    if parent.startswith("/"):
        runner.run(host, ["mkdir", "-p", "--", parent])


def ensure_account_absent(s3: MmS3, account_name: str) -> None:
    """Delete ``account_name`` when listed so a retry is idempotent."""
    if not account_name:
        return
    try:
        listed = s3.account_list(account_name)
    except RuntimeError:
        return
    if not account_exists(listed, account_name):
        return
    logger.info("Deleting leftover CES S3 account %s before recreate", account_name)
    try:
        s3.account_delete(account_name)
    except RuntimeError as exc:
        logger.warning("Could not delete leftover account %s: %s", account_name, exc)


def recreate_deploy_s3_bucket(
    runner: CommandRunner,
    host: str,
    *,
    account_name: str,
    bucket_name: str,
    buckets_path: str,
    bucket_fs_path: str,
    uid: int,
    gid: int,
) -> None:
    """
    Delete and recreate the shared lab bucket (clears a sticky Deny ``s3:*`` policy).

    Use when S3 API DeleteBucketPolicy is itself AccessDenied. Safe only for the
    deploy-time test bucket (``zypper-test``), not customer data.
    """
    mms3_bin = resolve_mm_binary(runner, host, "mms3")
    s3 = MmS3(runner, host, binary=mms3_bin)
    logger.warning(
        "Recreating CES S3 bucket %s to clear a stuck policy / AccessDenied lock",
        bucket_name,
    )
    try:
        s3.bucket_delete(bucket_name, force=True)
    except RuntimeError as exc:
        logger.info("bucket delete before recreate: %s", exc)
    # Wipe FS tree so NooBaa NSFS config (incl. policy) under the path is gone.
    if bucket_fs_path.startswith("/") and bucket_fs_path.rstrip("/") != buckets_path.rstrip("/"):
        runner.run(host, ["rm", "-rf", "--", bucket_fs_path])
    ensure_s3_fs_paths(runner, host, buckets_path, bucket_fs_path, uid=uid, gid=gid)
    s3.bucket_create(
        bucket_name,
        account_name=account_name,
        filesystem_path=bucket_fs_path,
    )
    ensure_s3_fs_paths(runner, host, buckets_path, bucket_fs_path, uid=uid, gid=gid)
    logger.info("CES S3 bucket %s recreated at %s", bucket_name, bucket_fs_path)


def ensure_s3_fs_paths(
    runner: CommandRunner,
    host: str,
    buckets_path: str,
    bucket_fs_path: str,
    *,
    uid: int,
    gid: int,
) -> None:
    """
    Create bucket dirs and chown to the S3 account uid/gid (NSFS write auth).

    Use for the **deploy-time** shared account/bucket. Ephemeral test accounts
    should use :func:`ensure_fresh_ephemeral_s3_path` so mms3 creates the tree.
    """
    runner.run(host, ["mkdir", "-p", buckets_path, bucket_fs_path])
    runner.run(host, ["chown", "-R", f"{uid}:{gid}", buckets_path])
    runner.run(host, ["chmod", "2770", buckets_path, bucket_fs_path])
    logger.info(
        "CES S3 FS paths ready: %s and %s owned by %s:%s",
        buckets_path,
        bucket_fs_path,
        uid,
        gid,
    )


def ensure_s3_allow_http(s3: MmS3) -> CesS3Config:
    """
    Lab clients use plain HTTP. Scale defaults to ALLOW_HTTP=false (HTTPS only).

    Enable HTTP when needed so boto3 ``http://<ces-ip>:6001`` works.
    """
    cfg = parse_s3_config(s3.config_list())
    if cfg.allow_http:
        logger.info(
            "CES S3 ALLOW_HTTP already true (HTTP port %s)",
            cfg.endpoint_port,
        )
        return cfg
    logger.info(
        "CES S3 ALLOW_HTTP is false (HTTPS %s only); enabling ALLOW_HTTP=true for lab tests",
        cfg.endpoint_ssl_port,
    )
    s3.config_change("ALLOW_HTTP=true")
    return parse_s3_config(s3.config_list())


def setup_ces_s3(
    spec: ClusterSpec,
    runner: CommandRunner,
    host: str,
    *,
    account_name: str = S3_ACCOUNT_NAME,
    bucket_name: str = S3_BUCKET_NAME,
    uid: int = S3_ACCOUNT_UID,
    gid: int = S3_ACCOUNT_GID,
) -> CesS3SetupResult:
    """
    Ensure S3 account + bucket exist for lab IO.

    Creates ``{filesystem.mount}/{S3_BUCKETS_SUBDIR}`` and a bucket directory under it.
    Enables ``ALLOW_HTTP=true --force`` so lab HTTP clients match Scale's NooBaa
    defaults without hanging on the interactive S3 restart prompt.
    Idempotent when account/bucket already listed by ``mms3``.
    """
    if "s3" not in spec.ces.protocols:
        raise RuntimeError(f"{spec.cluster_id}: setup_ces_s3 called but s3 not in ces.protocols")

    mount = spec.filesystem.mount.rstrip("/")
    buckets_path = f"{mount}/{S3_BUCKETS_SUBDIR}"
    bucket_fs_path = f"{buckets_path}/{bucket_name}"

    # NSFS authorizes PutObject with the account uid/gid against the bucket dir.
    # Root-owned mkdir → AccessDenied on write; chown before account/bucket use.
    ensure_s3_fs_paths(runner, host, buckets_path, bucket_fs_path, uid=uid, gid=gid)

    mms3_bin = resolve_mm_binary(runner, host, "mms3")
    s3 = MmS3(runner, host, binary=mms3_bin)

    cfg = ensure_s3_allow_http(s3)

    listed = s3.account_list()
    if account_exists(listed, account_name):
        logger.info("CES S3 account %s already present; skipping create", account_name)
    else:
        logger.info(
            "Creating CES S3 account %s uid=%s gid=%s path=%s",
            account_name,
            uid,
            gid,
            buckets_path,
        )
        created = s3.account_create(
            account_name,
            uid=uid,
            gid=gid,
            new_buckets_path=buckets_path,
        )
        # Validate keys parse (secrets not returned to caller / run.yaml).
        parse_mms3_access_secret(created, account_name=account_name)

    buckets = s3.bucket_list()
    if bucket_exists(buckets, bucket_name):
        logger.info("CES S3 bucket %s already present; skipping create", bucket_name)
    else:
        logger.info(
            "Creating CES S3 bucket %s for %s at %s",
            bucket_name,
            account_name,
            bucket_fs_path,
        )
        s3.bucket_create(
            bucket_name,
            account_name=account_name,
            filesystem_path=bucket_fs_path,
        )
    # Bucket create may adjust the path; keep ownership for PutObject.
    ensure_s3_fs_paths(runner, host, buckets_path, bucket_fs_path, uid=uid, gid=gid)

    result = CesS3SetupResult(
        account_name=account_name,
        bucket_name=bucket_name,
        buckets_path=buckets_path,
        bucket_fs_path=bucket_fs_path,
        port=cfg.client_port,
        ssl_port=cfg.endpoint_ssl_port,
        allow_http=cfg.allow_http,
        scheme=cfg.scheme,
        uid=uid,
        gid=gid,
    )
    spec.resolved["s3"] = result.to_manifest()
    logger.info(
        "CES S3 ready: account=%s bucket=%s %s://<ces-ip>:%s path=%s",
        account_name,
        bucket_name,
        result.scheme,
        result.port,
        bucket_fs_path,
    )
    return result
