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
)
from framework.context.models import ClusterSpec
from helpers.ssh import CommandRunner
from library.scale.mms3 import MmS3, parse_mms3_access_secret
from library.scale.paths import resolve_mm_binary

logger = logging.getLogger(__name__)

_PORT = re.compile(r"(?i)port\s*[:=]\s*(?P<port>\d+)")


@dataclass(frozen=True)
class CesS3SetupResult:
    account_name: str
    bucket_name: str
    buckets_path: str
    bucket_fs_path: str
    port: int
    uid: int
    gid: int

    def to_manifest(self) -> dict[str, Any]:
        """Non-secret metadata for run.yaml (keys fetched later via mms3 list)."""
        return asdict(self)


def parse_s3_port(config_list_output: str, *, default: int = S3_DEFAULT_PORT) -> int:
    for line in (config_list_output or "").splitlines():
        match = _PORT.search(line)
        if match:
            return int(match.group("port"))
    return default


def account_exists(list_output: str, account_name: str) -> bool:
    for line in (list_output or "").splitlines():
        if line.strip().startswith(account_name) or f" {account_name} " in f" {line} ":
            return account_name in line.split()
    return account_name in (list_output or "")


def bucket_exists(list_output: str, bucket_name: str) -> bool:
    for line in (list_output or "").splitlines():
        if line.strip().startswith(bucket_name) or bucket_name in line.split():
            return True
    return False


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
    Idempotent when account/bucket already listed by ``mms3``.
    """
    if "s3" not in spec.ces.protocols:
        raise RuntimeError(f"{spec.cluster_id}: setup_ces_s3 called but s3 not in ces.protocols")

    mount = spec.filesystem.mount.rstrip("/")
    buckets_path = f"{mount}/{S3_BUCKETS_SUBDIR}"
    bucket_fs_path = f"{buckets_path}/{bucket_name}"

    runner.run(host, ["mkdir", "-p", buckets_path, bucket_fs_path])

    mms3_bin = resolve_mm_binary(runner, host, "mms3")
    s3 = MmS3(runner, host, binary=mms3_bin)

    port = parse_s3_port(s3.config_list())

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

    result = CesS3SetupResult(
        account_name=account_name,
        bucket_name=bucket_name,
        buckets_path=buckets_path,
        bucket_fs_path=bucket_fs_path,
        port=port,
        uid=uid,
        gid=gid,
    )
    spec.resolved["s3"] = result.to_manifest()
    logger.info(
        "CES S3 ready: account=%s bucket=%s port=%s path=%s",
        account_name,
        bucket_name,
        port,
        bucket_fs_path,
    )
    return result
