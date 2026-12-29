"""Zipper account admin coverage via radosgw-admin (parity with CES mms3 admin).

Markers: ``zipper_accounts``, ``zipper``, ``auth``, ``tier1``, ``scale``.
TC shape: S3-TC-060 … S3-TC-071 (Zipper-native; assert radosgw-admin errors).
"""

from __future__ import annotations

import uuid

import pytest

from framework.fixtures.s3_io import delete_object, list_buckets, put_object_bytes
from library.s3.client import S3ClientConfig, build_s3_client, get_object_bytes, sha256_bytes
from library.zgw.admin import RadosgwAdmin, random_access_key, random_secret_key
from tests.s3._support import step

pytest.importorskip("botocore")
from botocore.exceptions import ClientError  # noqa: E402

pytestmark = [
    pytest.mark.zipper,
    pytest.mark.zipper_accounts,
    pytest.mark.auth,
    pytest.mark.scale,
    pytest.mark.tier1,
]


def _run_id() -> str:
    return uuid.uuid4().hex[:10]


def _client(endpoint: str, access: str, secret: str):
    return build_s3_client(
        S3ClientConfig(
            endpoint_url=endpoint.rstrip("/") + "/",
            access_key=access,
            secret_key=secret,
            verify_ssl=False,
        )
    )


def test_user_create_list_delete_and_io(
    zipper_admin: RadosgwAdmin,
    zipper_endpoint: str,
) -> None:
    """S3-TC-060 (Zipper): Create → list → bucket IO (SHA-256) → delete user."""
    run_id = _run_id()
    name = f"zyp-acc-{run_id}"
    uid = 9400 + (int(run_id[:4], 16) % 400)
    bucket = f"acc-bkt-{run_id}"
    zipper_admin.ensure_user_absent(name)
    try:
        step("Create user %s uid=%s", name, uid)
        keys = zipper_admin.create_ephemeral_user(
            uid=name,
            posix_uid=uid,
            access_key=random_access_key(),
            secret_key=random_secret_key(),
            bind_bucket=bucket,
        )
        step("Verify user %s appears in user list", name)
        assert zipper_admin.user_exists(name)
        info = zipper_admin.user_info(name)
        assert name in info
        client = _client(zipper_endpoint, keys.access_key, keys.secret_key)
        step("Authenticate and ListBuckets")
        names = list_buckets(client)
        assert isinstance(names, list)
        body = b"account-admin-" + run_id.encode()
        key = f"k-{run_id}"
        step("Put/get object in bucket %s (SHA-256)", bucket)
        put_object_bytes(client, bucket, key, body)
        try:
            assert get_object_bytes(client, bucket, key) == body
            assert sha256_bytes(get_object_bytes(client, bucket, key)) == sha256_bytes(body)
        finally:
            delete_object(client, bucket, key)
    finally:
        step("Cleanup: delete user %s", name)
        zipper_admin.ensure_user_absent(name)
        assert not zipper_admin.user_exists(name)


def test_user_create_duplicate_rejected(zipper_admin: RadosgwAdmin) -> None:
    """S3-TC-061 (Zipper): Duplicate user create is rejected."""
    run_id = _run_id()
    name = f"zyp-dup-{run_id}"
    uid = 9500 + (int(run_id[:4], 16) % 50)
    zipper_admin.ensure_user_absent(name)
    try:
        step("Create user %s once", name)
        zipper_admin.user_create(
            name,
            access_key=random_access_key(),
            secret_key=random_secret_key(),
        )
        zipper_admin.ensure_unix_user(unix_name=f"zgw{uid}", uid=uid, gid=uid)
        step("Expect duplicate create of %s to fail", name)
        with pytest.raises(RuntimeError):
            zipper_admin.user_create(
                name,
                access_key=random_access_key(),
                secret_key=random_secret_key(),
            )
    finally:
        zipper_admin.ensure_user_absent(name)


def test_user_create_empty_uid_rejected(zipper_admin: RadosgwAdmin) -> None:
    """S3-TC-062 (Zipper): Empty uid is rejected by the admin helper."""
    step("Expect create with empty uid to fail")
    with pytest.raises(ValueError):
        zipper_admin.user_create("")


def test_user_create_negative_posix_rejected(zipper_admin: RadosgwAdmin) -> None:
    """S3-TC-063 (Zipper): Negative POSIX uid/gid is rejected."""
    run_id = _run_id()
    name = f"zyp-neg-{run_id}"
    step("Expect create_ephemeral_user with negative uid to fail")
    with pytest.raises(ValueError):
        zipper_admin.create_ephemeral_user(uid=name, posix_uid=-1)


def test_user_create_delete_recreate(
    zipper_admin: RadosgwAdmin,
    zipper_endpoint: str,
) -> None:
    """S3-TC-065 (Zipper): Delete then recreate the same uid."""
    run_id = _run_id()
    name = f"zyp-rc-{run_id}"
    uid = 9450 + (int(run_id[:4], 16) % 40)
    bucket = f"rc-bkt-{run_id}"
    zipper_admin.ensure_user_absent(name)
    try:
        step("Create user %s", name)
        zipper_admin.create_ephemeral_user(
            uid=name,
            posix_uid=uid,
            access_key=random_access_key(),
            secret_key=random_secret_key(),
            bind_bucket=bucket,
        )
        step("Delete user %s and confirm absent", name)
        zipper_admin.user_rm(name)
        assert not zipper_admin.user_exists(name)
        step("Recreate user %s", name)
        again = zipper_admin.create_ephemeral_user(
            uid=name,
            posix_uid=uid,
            access_key=random_access_key(),
            secret_key=random_secret_key(),
            bind_bucket=f"{bucket}-2",
        )
        assert len(again.access_key) >= 16
        assert zipper_admin.user_exists(name)
        client = _client(zipper_endpoint, again.access_key, again.secret_key)
        assert isinstance(list_buckets(client), list)
    finally:
        zipper_admin.ensure_user_absent(name)


def test_user_info_nonexistent(zipper_admin: RadosgwAdmin) -> None:
    """S3-TC-066 (Zipper): Info for nonexistent user errors or is empty."""
    missing = f"zyp-missing-{_run_id()}"
    step("user info for nonexistent %s", missing)
    try:
        out = zipper_admin.user_info(missing)
    except RuntimeError:
        step("user info raised RuntimeError (acceptable)")
        return
    assert missing not in out.split()


def test_user_key_rotation(
    zipper_admin: RadosgwAdmin,
    zipper_endpoint: str,
) -> None:
    """S3-TC-068 (Zipper): Rotate keys; old credentials stop working."""
    run_id = _run_id()
    name = f"zyp-upd-{run_id}"
    uid = 9460 + (int(run_id[:4], 16) % 30)
    bucket = f"upd-bkt-{run_id}"
    zipper_admin.ensure_user_absent(name)
    try:
        step("Create user %s and capture original keys", name)
        old = zipper_admin.create_ephemeral_user(
            uid=name,
            posix_uid=uid,
            access_key=random_access_key(),
            secret_key=random_secret_key(),
            bind_bucket=bucket,
        )
        new_access = random_access_key()
        new_secret = random_secret_key()
        step("Rotate keys for user %s", name)
        zipper_admin.key_rm(name, access_key=old.access_key)
        zipper_admin.key_create(name, access_key=new_access, secret_key=new_secret)
        step("Confirm old keys fail and new keys ListBuckets")
        with pytest.raises(ClientError):
            list_buckets(_client(zipper_endpoint, old.access_key, old.secret_key))
        client = _client(zipper_endpoint, new_access, new_secret)
        assert isinstance(list_buckets(client), list)
    finally:
        zipper_admin.ensure_user_absent(name)


def test_user_create_with_explicit_keys(
    zipper_admin: RadosgwAdmin,
    zipper_endpoint: str,
) -> None:
    """S3-TC-070 (Zipper): Create with explicit access/secret keys."""
    run_id = _run_id()
    name = f"zyp-ak-{run_id}"
    uid = 9470 + (int(run_id[:4], 16) % 20)
    access = random_access_key()
    secret = random_secret_key()
    zipper_admin.ensure_user_absent(name)
    try:
        step("Create user %s with caller-supplied keys", name)
        keys = zipper_admin.create_ephemeral_user(
            uid=name,
            posix_uid=uid,
            access_key=access,
            secret_key=secret,
            bind_bucket=f"ak-bkt-{run_id}",
        )
        assert keys.access_key == access
        client = _client(zipper_endpoint, access, secret)
        assert isinstance(list_buckets(client), list)
    finally:
        zipper_admin.ensure_user_absent(name)


def test_user_create_invalid_short_keys_rejected(zipper_admin: RadosgwAdmin) -> None:
    """S3-TC-071 (Zipper): Obviously invalid short keys are rejected."""
    run_id = _run_id()
    name = f"zyp-badak-{run_id}"
    zipper_admin.ensure_user_absent(name)
    try:
        step("Expect create %s with short keys to fail", name)
        with pytest.raises(RuntimeError):
            zipper_admin.user_create(
                name,
                access_key="short",
                secret_key="also-too-short",
            )
    finally:
        zipper_admin.ensure_user_absent(name)
