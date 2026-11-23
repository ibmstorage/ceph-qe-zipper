"""CES S3 account admin (mms3) + light multi-account scale."""

from __future__ import annotations

import uuid

import pytest

from constants.defaults import S3_ACCOUNT_SCALE_N
from framework.fixtures.s3_io import (
    build_s3_client_with_ces_fallback,
    delete_object,
    put_object_bytes,
)
from library.s3.client import get_object_bytes
from library.scale.mms3 import MmS3, parse_mms3_access_secret
from library.scale.paths import resolve_mm_binary

pytest.importorskip("botocore")
from botocore.exceptions import ClientError  # noqa: E402

pytestmark = [pytest.mark.auth, pytest.mark.ces, pytest.mark.s3, pytest.mark.scale]


@pytest.fixture
def mms3(admin_private_ip: str, ssh_runner, require_s3: None) -> MmS3:
    binary = resolve_mm_binary(ssh_runner, admin_private_ip, "mms3")
    return MmS3(ssh_runner, admin_private_ip, binary=binary)


def test_account_list_includes_setup(
    mms3: MmS3,
    s3_account_name: str,
) -> None:
    listed = mms3.account_list(s3_account_name)
    assert s3_account_name in listed
    keys = parse_mms3_access_secret(listed, account_name=s3_account_name)
    assert len(keys.access_key) >= 16
    assert len(keys.secret_key) >= 20


def test_account_keys_work_for_api(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"account-ok")
    try:
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == b"account-ok"
    finally:
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_second_account_isolation(
    mms3: MmS3,
    ssh_runner,
    admin_private_ip: str,
    s3_manifest: dict,
    ces_addresses: tuple[str, ...],
    s3_port: int,
    s3_bucket_name: str,
    s3_object_key: str,
    filesystem_mount: str,
) -> None:
    """Create a second account; it must not write the primary bucket."""
    run_id = uuid.uuid4().hex[:10]
    other = f"zyp-iso-{run_id}"
    uid = int(s3_manifest.get("uid") or 9101) + 50
    gid = int(s3_manifest.get("gid") or 9101) + 50
    base = f"{filesystem_mount.rstrip('/')}/s3-iso-{run_id}"
    ssh_runner.run(admin_private_ip, ["mkdir", "-p", base])
    ssh_runner.run(admin_private_ip, ["chown", "-R", f"{uid}:{gid}", base])
    try:
        created = mms3.account_create(
            other,
            uid=uid,
            gid=gid,
            new_buckets_path=base,
        )
        keys = parse_mms3_access_secret(created, account_name=other)
        client, _ = build_s3_client_with_ces_fallback(
            ces_addresses=ces_addresses,
            port=s3_port,
            access_key=keys.access_key,
            secret_key=keys.secret_key,
        )
        with pytest.raises(ClientError):
            put_object_bytes(client, s3_bucket_name, s3_object_key, b"nope")
    finally:
        try:
            mms3.account_delete(other)
        except RuntimeError:
            pass


@pytest.mark.load
def test_account_scale_n(
    mms3: MmS3,
    ssh_runner,
    admin_private_ip: str,
    filesystem_mount: str,
    ces_addresses: tuple[str, ...],
    s3_port: int,
) -> None:
    """Create N accounts, each with a bucket + small PUT (lab default N=10)."""
    n = S3_ACCOUNT_SCALE_N
    run_id = uuid.uuid4().hex[:8]
    created: list[tuple[str, str]] = []  # (account, bucket)
    mount = filesystem_mount.rstrip("/")
    try:
        for index in range(n):
            name = f"zyp-sc-{run_id}-{index}"
            path = f"{mount}/s3-scale/{run_id}/{name}"
            uid = 9300 + index
            gid = 9300 + index
            ssh_runner.run(admin_private_ip, ["mkdir", "-p", path])
            ssh_runner.run(admin_private_ip, ["chown", "-R", f"{uid}:{gid}", path])
            out = mms3.account_create(
                name,
                uid=uid,
                gid=gid,
                new_buckets_path=path,
            )
            keys = parse_mms3_access_secret(out, account_name=name)
            bucket = f"sc-bkt-{run_id}-{index}"
            bpath = f"{path}/{bucket}"
            ssh_runner.run(admin_private_ip, ["mkdir", "-p", bpath])
            ssh_runner.run(admin_private_ip, ["chown", "-R", f"{uid}:{gid}", bpath])
            mms3.bucket_create(bucket, account_name=name, filesystem_path=bpath)
            created.append((name, bucket))
            client, _ = build_s3_client_with_ces_fallback(
                ces_addresses=ces_addresses,
                port=s3_port,
                access_key=keys.access_key,
                secret_key=keys.secret_key,
            )
            key = f"ping-{run_id}"
            put_object_bytes(client, bucket, key, b"pong")
            try:
                assert get_object_bytes(client, bucket, key) == b"pong"
            finally:
                delete_object(client, bucket, key)
        listed = mms3.account_list()
        for name, _bucket in created:
            assert name in listed
    finally:
        for name, bucket in created:
            try:
                mms3.bucket_delete(bucket)
            except RuntimeError:
                pass
            try:
                mms3.account_delete(name)
            except RuntimeError:
                pass
