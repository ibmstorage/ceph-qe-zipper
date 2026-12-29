"""Zipper / ZGW account checks via radosgw-admin (parity with CES mms3 accounts).

Markers: ``zipper_accounts``, ``zipper``, ``auth``, ``scale``.
TC shape: S3-TC-050 … S3-TC-053 (Zipper-native admin, not mms3).
"""

from __future__ import annotations

import uuid

import pytest

from constants.defaults import S3_ACCOUNT_SCALE_N
from framework.fixtures.s3_io import delete_object, put_object_bytes
from library.s3.client import S3ClientConfig, build_s3_client, get_object_bytes
from library.zgw.admin import RadosgwAdmin, random_access_key, random_secret_key
from tests.s3._support import step

pytest.importorskip("botocore")
from botocore.exceptions import ClientError  # noqa: E402

pytestmark = [
    pytest.mark.zipper,
    pytest.mark.zipper_accounts,
    pytest.mark.auth,
    pytest.mark.scale,
]


def _client(endpoint: str, access: str, secret: str):
    return build_s3_client(
        S3ClientConfig(
            endpoint_url=endpoint.rstrip("/") + "/",
            access_key=access,
            secret_key=secret,
            verify_ssl=False,
        )
    )


def test_deploy_user_listed(
    zipper_admin: RadosgwAdmin,
    s3_account_name: str,
    s3_credentials: tuple[str, str],
) -> None:
    """S3-TC-050 (Zipper): Deploy ``testid`` appears in user list with usable keys."""
    step("List deploy user %s", s3_account_name)
    assert zipper_admin.user_exists(s3_account_name)
    info = zipper_admin.user_info(s3_account_name)
    assert s3_account_name in info
    access, secret = s3_credentials
    assert len(access) >= 16
    assert len(secret) >= 20


def test_deploy_user_keys_work_for_api(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-051 (Zipper): Deploy user keys perform put/get."""
    step("Put object with deploy user keys")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, b"account-ok")
    try:
        step("Confirm GET body matches put")
        assert get_object_bytes(s3_client, s3_bucket_name, s3_object_key) == b"account-ok"
    finally:
        step("Cleanup: delete object")
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_second_user_isolation(
    zipper_admin: RadosgwAdmin,
    zipper_endpoint: str,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-052 (Zipper): Second user cannot write the primary deploy bucket."""
    run_id = uuid.uuid4().hex[:10]
    other = f"zyp-iso-{run_id}"
    uid = 9400 + (int(run_id[:4], 16) % 400)
    zipper_admin.ensure_user_absent(other)
    try:
        step("Create second user %s uid=%s", other, uid)
        keys = zipper_admin.create_ephemeral_user(
            uid=other,
            posix_uid=uid,
            access_key=random_access_key(),
            secret_key=random_secret_key(),
            bind_bucket=f"iso-{run_id}",
        )
        client = _client(zipper_endpoint, keys.access_key, keys.secret_key)
        step("Expect PutObject from second user on primary bucket to fail")
        with pytest.raises(ClientError):
            put_object_bytes(client, s3_bucket_name, s3_object_key, b"nope")
    finally:
        step("Cleanup: delete user %s", other)
        zipper_admin.ensure_user_absent(other)


@pytest.mark.load
def test_user_scale_n(
    zipper_admin: RadosgwAdmin,
    zipper_endpoint: str,
) -> None:
    """S3-TC-053 (Zipper): Create N users each with a bucket and put/get."""
    n = S3_ACCOUNT_SCALE_N
    run_id = uuid.uuid4().hex[:8]
    created: list[str] = []
    step("Create %s users, each with a bucket and put/get", n)
    try:
        for index in range(n):
            name = f"zyp-sc-{run_id}-{index}"
            posix_uid = 9300 + index
            zipper_admin.ensure_user_absent(name)
            bucket = f"sc-bkt-{run_id}-{index}"
            keys = zipper_admin.create_ephemeral_user(
                uid=name,
                posix_uid=posix_uid,
                access_key=random_access_key(),
                secret_key=random_secret_key(),
                bind_bucket=bucket,
            )
            created.append(name)
            client = _client(zipper_endpoint, keys.access_key, keys.secret_key)
            key = f"ping-{run_id}"
            step("Put object in bucket %s and confirm GET body", bucket)
            put_object_bytes(client, bucket, key, b"pong")
            try:
                assert get_object_bytes(client, bucket, key) == b"pong"
            finally:
                delete_object(client, bucket, key)
        step("Confirm all created users appear in user list")
        for name in created:
            assert zipper_admin.user_exists(name)
    finally:
        step("Cleanup: delete %s users", len(created))
        for name in created:
            zipper_admin.ensure_user_absent(name)
