"""CES S3 account admin (mms3) + light multi-account scale."""

from __future__ import annotations

import pytest
from botocore.exceptions import ClientError

from constants.defaults import S3_ACCOUNT_SCALE_N
from framework.fixtures.s3_io import build_s3_client_with_ces_fallback, put_object_bytes
from library.s3.client import get_object_bytes
from library.scale.mms3 import MmS3, parse_mms3_access_secret
from library.scale.paths import resolve_mm_binary

pytestmark = [pytest.mark.auth, pytest.mark.ces, pytest.mark.s3, pytest.mark.scale]


@pytest.fixture
def mms3(admin_private_ip: str, ssh_runner, require_s3: None) -> MmS3:
    binary = resolve_mm_binary(ssh_runner, admin_private_ip, "mms3")
    return MmS3(ssh_runner, admin_private_ip, binary=binary)


def test_s3_a01_a02_account_list_includes_setup(
    mms3: MmS3,
    s3_account_name: str,
) -> None:
    listed = mms3.account_list(s3_account_name)
    assert s3_account_name in listed
    keys = parse_mms3_access_secret(listed, account_name=s3_account_name)
    assert len(keys.access_key) >= 16
    assert len(keys.secret_key) >= 20


def test_s3_a04_keys_work_for_api(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"account-ok")
    assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == b"account-ok"


def test_s3_a05_a06_second_account_isolation(
    mms3: MmS3,
    ssh_runner,
    admin_private_ip: str,
    s3_manifest: dict,
    ces_addresses: tuple[str, ...],
    s3_port: int,
    s3_bucket_name: str,
    filesystem_mount: str,
) -> None:
    """Create a second account; it must not list/use the primary bucket."""
    other = "zypper-s3-b"
    uid = int(s3_manifest.get("uid") or 9101) + 50
    gid = int(s3_manifest.get("gid") or 9101) + 50
    base = f"{filesystem_mount.rstrip('/')}/s3-b"
    ssh_runner.run(admin_private_ip, ["mkdir", "-p", base])
    try:
        if other not in mms3.account_list():
            created = mms3.account_create(
                other,
                uid=uid,
                gid=gid,
                new_buckets_path=base,
            )
            keys = parse_mms3_access_secret(created, account_name=other)
        else:
            keys = parse_mms3_access_secret(mms3.account_list(other), account_name=other)
        client, _ = build_s3_client_with_ces_fallback(
            ces_addresses=ces_addresses,
            port=s3_port,
            access_key=keys.access_key,
            secret_key=keys.secret_key,
        )
        # Own list may be empty or only own buckets — primary bucket must not be writable.
        with pytest.raises(ClientError):
            put_object_bytes(client, s3_bucket_name, "deny-me", b"nope")
    finally:
        try:
            mms3.account_delete(other)
        except RuntimeError:
            pass


@pytest.mark.load
def test_s3_a20_a21_account_scale_n(
    mms3: MmS3,
    ssh_runner,
    admin_private_ip: str,
    filesystem_mount: str,
    ces_addresses: tuple[str, ...],
    s3_port: int,
) -> None:
    """Create N accounts, each with a bucket + small PUT (lab default N=10)."""
    n = S3_ACCOUNT_SCALE_N
    created: list[str] = []
    mount = filesystem_mount.rstrip("/")
    try:
        for index in range(n):
            name = f"zypper-scale-{index}"
            path = f"{mount}/s3-scale/{name}"
            ssh_runner.run(admin_private_ip, ["mkdir", "-p", path])
            if name not in mms3.account_list():
                out = mms3.account_create(
                    name,
                    uid=9200 + index,
                    gid=9200 + index,
                    new_buckets_path=path,
                )
                keys = parse_mms3_access_secret(out, account_name=name)
            else:
                keys = parse_mms3_access_secret(mms3.account_list(name), account_name=name)
            created.append(name)
            bucket = f"scale-bkt-{index}"
            bpath = f"{path}/{bucket}"
            ssh_runner.run(admin_private_ip, ["mkdir", "-p", bpath])
            if bucket not in mms3.bucket_list():
                mms3.bucket_create(bucket, account_name=name, filesystem_path=bpath)
            client, _ = build_s3_client_with_ces_fallback(
                ces_addresses=ces_addresses,
                port=s3_port,
                access_key=keys.access_key,
                secret_key=keys.secret_key,
            )
            put_object_bytes(client, bucket, "ping", b"pong")
            assert get_object_bytes(client, bucket, "ping") == b"pong"
        listed = mms3.account_list()
        for name in created:
            assert name in listed
    finally:
        for index, name in enumerate(created):
            bucket = f"scale-bkt-{index}"
            try:
                mms3.bucket_delete(bucket)
            except RuntimeError:
                pass
            try:
                mms3.account_delete(name)
            except RuntimeError:
                pass
