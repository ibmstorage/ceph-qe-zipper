"""CES S3 deploy-account checks + ephemeral isolation / scale (mms3).

Markers: ``auth``, ``ces``, ``s3``, ``scale`` (scale-N also ``load``).
TC range: S3-TC-050 … S3-TC-053 — see ``docs/s3-test-cases.md``.
Ephemeral trees use ``ensure_fresh_ephemeral_s3_path`` so mms3 owns mkdir/chown.
"""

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
from tests.s3._support import step
from workflows.scale.ces_s3_setup import (
    ensure_account_absent,
    ensure_fresh_ephemeral_s3_path,
    remove_ephemeral_s3_tree,
)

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
    """S3-TC-050: Deploy account appears in mms3 account list with usable keys.

    Objective: Setup account is listed and keys parse for API use.
    Prerequisites: Common live S3; SSH admin; ``mms3``; deploy account name.
    Validates: Account name in list; access key length >= 16; secret length >= 20.
    Acceptance: Parsed keys meet length floors.
    """
    step("List deploy account %s", s3_account_name)
    listed = mms3.account_list(s3_account_name)
    assert s3_account_name in listed
    step("Confirm listed keys meet length floors")
    keys = parse_mms3_access_secret(listed, account_name=s3_account_name)
    assert len(keys.access_key) >= 16
    assert len(keys.secret_key) >= 20


def test_account_keys_work_for_api(s3_client, s3_bucket_name: str, s3_object_key: str) -> None:
    """S3-TC-051: Deploy account keys perform put/get.

    Objective: Keys fetched for the deploy account authenticate object IO.
    Prerequisites: Common live S3; writable deploy bucket.
    Validates: GET == PUT body.
    Acceptance: Round-trip succeeds; object deleted in finally.
    """
    step("Put object with deploy account keys")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"account-ok")
    try:
        step("Confirm GET body matches put")
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == b"account-ok"
    finally:
        step("Cleanup: delete object")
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
    """S3-TC-052: Second account cannot write the primary deploy bucket.

    Objective: Cross-account write isolation for NSFS accounts.
    Prerequisites: Common live S3; admin SSH; ephemeral path under ``/s3-iso-<uuid>``.
    Validates: PutObject from second account to primary bucket raises ClientError.
    Acceptance: Deny on foreign write; account deleted and FS tree removed in finally.
    """
    run_id = uuid.uuid4().hex[:10]
    other = f"zyp-iso-{run_id}"
    uid = int(s3_manifest.get("uid") or 9101) + 50
    gid = int(s3_manifest.get("gid") or 9101) + 50
    base = f"{filesystem_mount.rstrip('/')}/s3-iso-{run_id}"
    step("Prepare: ensure account %s absent and path %s is fresh", other, base)
    ensure_account_absent(mms3, other)
    ensure_fresh_ephemeral_s3_path(ssh_runner, admin_private_ip, base)
    try:
        step("Create second account %s on %s", other, base)
        # Let mms3 create + chown the path (avoids "directory already exists" note).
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
        step("Expect PutObject from second account on primary bucket to fail")
        with pytest.raises(ClientError):
            put_object_bytes(client, s3_bucket_name, s3_object_key, b"nope")
    finally:
        step("Cleanup: delete account %s and remove tree %s", other, base)
        try:
            mms3.account_delete(other)
        except RuntimeError:
            pass
        try:
            remove_ephemeral_s3_tree(ssh_runner, admin_private_ip, base)
        except (RuntimeError, ValueError):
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
    """S3-TC-053: Create N accounts each with a bucket and put/get.

    Objective: Light multi-account scale (lab default N from S3_ACCOUNT_SCALE_N).
    Prerequisites: Common live S3; admin SSH; space under ``/s3-scale/<run_id>/``.
    Validates: Each GET == b"pong"; every account name appears in mms3 account list.
    Acceptance: All N succeed; buckets/accounts deleted; run tree ``rm -rf`` in finally.
    """
    n = S3_ACCOUNT_SCALE_N
    run_id = uuid.uuid4().hex[:8]
    created: list[tuple[str, str]] = []  # (account, bucket)
    mount = filesystem_mount.rstrip("/")
    run_root = f"{mount}/s3-scale/{run_id}"
    step("Create %s accounts, each with a bucket and put/get", n)
    try:
        for index in range(n):
            name = f"zyp-sc-{run_id}-{index}"
            path = f"{run_root}/{name}"
            uid = 9300 + index
            gid = 9300 + index
            ensure_account_absent(mms3, name)
            ensure_fresh_ephemeral_s3_path(ssh_runner, admin_private_ip, path)
            out = mms3.account_create(
                name,
                uid=uid,
                gid=gid,
                new_buckets_path=path,
            )
            keys = parse_mms3_access_secret(out, account_name=name)
            bucket = f"sc-bkt-{run_id}-{index}"
            bpath = f"{path}/{bucket}"
            # Fresh bucket path so mms3 sets ownership (no pre-mkdir).
            ensure_fresh_ephemeral_s3_path(ssh_runner, admin_private_ip, bpath)
            mms3.bucket_create(bucket, account_name=name, filesystem_path=bpath)
            created.append((name, bucket))
            client, _ = build_s3_client_with_ces_fallback(
                ces_addresses=ces_addresses,
                port=s3_port,
                access_key=keys.access_key,
                secret_key=keys.secret_key,
            )
            key = f"ping-{run_id}"
            step("Put object in bucket %s and confirm GET body", bucket)
            put_object_bytes(client, bucket, key, b"pong")
            try:
                assert get_object_bytes(client, bucket, key) == b"pong"
            finally:
                delete_object(client, bucket, key)
        step("Confirm all created accounts appear in account list")
        listed = mms3.account_list()
        for name, _bucket in created:
            assert name in listed
    finally:
        step("Cleanup: delete accounts, buckets, and tree %s", run_root)
        for name, bucket in created:
            try:
                mms3.bucket_delete(bucket)
            except RuntimeError:
                pass
            try:
                mms3.account_delete(name)
            except RuntimeError:
                pass
        try:
            remove_ephemeral_s3_tree(ssh_runner, admin_private_ip, run_root)
        except (RuntimeError, ValueError):
            pass
