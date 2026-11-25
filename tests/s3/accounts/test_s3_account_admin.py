"""mms3 account admin coverage (ces_s3 account behaviors) with validation.

Markers: ``auth``, ``tier1``, ``ces``, ``s3``, ``scale``.
TC range: S3-TC-060 … S3-TC-071 — see ``docs/s3-test-cases.md``.
Ephemeral paths under ``/s3-acc/<run_id>``; mms3 owns mkdir/chown after fresh-path prep.
"""

from __future__ import annotations

import uuid

import pytest

from framework.fixtures.s3_io import (
    build_s3_client_with_ces_fallback,
    delete_object,
    list_buckets,
    put_object_bytes,
)
from library.s3.client import get_object_bytes, sha256_bytes
from library.scale.mms3 import MmS3, parse_mms3_access_secret
from library.scale.paths import resolve_mm_binary
from tests.s3._support import step
from workflows.scale.ces_s3_setup import (
    ensure_account_absent,
    ensure_fresh_ephemeral_s3_path,
    remove_ephemeral_s3_tree,
)

pytestmark = [
    pytest.mark.auth,
    pytest.mark.ces,
    pytest.mark.s3,
    pytest.mark.scale,
    pytest.mark.tier1,
]


@pytest.fixture
def mms3(admin_private_ip: str, ssh_runner, require_s3: None) -> MmS3:
    binary = resolve_mm_binary(ssh_runner, admin_private_ip, "mms3")
    return MmS3(ssh_runner, admin_private_ip, binary=binary)


def _run_id() -> str:
    return uuid.uuid4().hex[:10]


def _mms3_secret_key() -> str:
    """40-char secret: alphanumeric only (mms3 rejects other lengths/charset)."""
    return uuid.uuid4().hex + uuid.uuid4().hex[:8]


def _ephemeral_account(run_id: str, suffix: str = "") -> tuple[str, int, int, str]:
    name = f"zyp-acc-{run_id}{suffix}"
    # Stay away from deploy defaults 9101 and scale-test bands.
    uid = 9400 + (int(run_id[:4], 16) % 400)
    gid = uid
    return name, uid, gid, name


def _prepare_account_path(
    mms3: MmS3,
    ssh_runner,
    admin_private_ip: str,
    name: str,
    path: str,
) -> None:
    """Idempotent prep: drop leftover account + FS tree so mms3 owns create."""
    step("Prepare: ensure account %s absent and path %s is fresh", name, path)
    ensure_account_absent(mms3, name)
    ensure_fresh_ephemeral_s3_path(ssh_runner, admin_private_ip, path)


def _cleanup_account_path(
    mms3: MmS3,
    ssh_runner,
    admin_private_ip: str,
    name: str,
    path: str,
) -> None:
    step("Cleanup: delete account %s and remove tree %s", name, path)
    try:
        mms3.account_delete(name)
    except RuntimeError:
        pass
    try:
        remove_ephemeral_s3_tree(ssh_runner, admin_private_ip, path)
    except (RuntimeError, ValueError):
        pass


def test_account_create_list_delete_and_io(
    mms3: MmS3,
    ssh_runner,
    admin_private_ip: str,
    filesystem_mount: str,
    ces_addresses: tuple[str, ...],
    s3_port: int,
    s3_scheme: str,
) -> None:
    """S3-TC-060: Create → list → bucket IO (SHA-256) → delete account.

    Objective: Happy-path mms3 account lifecycle with authenticated put/get.
    Prerequisites: Admin SSH; fresh ephemeral ``/s3-acc/<run_id>``; CES endpoint.
    Validates: Name/uid/path in list; ListBuckets works; GET SHA-256 matches PUT; account gone after delete.
    Acceptance: All asserts; account + FS tree cleaned in finally.
    """
    run_id = _run_id()
    name, uid, gid, _ = _ephemeral_account(run_id)
    path = f"{filesystem_mount.rstrip('/')}/s3-acc/{run_id}"
    _prepare_account_path(mms3, ssh_runner, admin_private_ip, name, path)
    try:
        step("Create account %s uid=%s gid=%s path=%s", name, uid, gid, path)
        created = mms3.account_create(name, uid=uid, gid=gid, new_buckets_path=path)
        keys = parse_mms3_access_secret(created, account_name=name)
        step("Verify account %s appears in mms3 account list", name)
        listed = mms3.account_list(name)
        assert name in listed
        assert str(uid) in listed
        assert path in listed or path.rstrip("/") in listed
        by_name = mms3.account_list(name)
        assert name in by_name
        step("Authenticate with new account keys and ListBuckets")
        client, _ = build_s3_client_with_ces_fallback(
            ces_addresses=ces_addresses,
            port=s3_port,
            access_key=keys.access_key,
            secret_key=keys.secret_key,
            scheme=s3_scheme,
        )
        # Account without a bucket may only list empty — keys must authenticate.
        names = list_buckets(client)
        assert isinstance(names, list)
        bucket = f"acc-bkt-{run_id}"
        bpath = f"{path}/{bucket}"
        step("Create bucket %s under account and put/get object (SHA-256)", bucket)
        ensure_fresh_ephemeral_s3_path(ssh_runner, admin_private_ip, bpath)
        mms3.bucket_create(bucket, account_name=name, filesystem_path=bpath)
        body = b"account-admin-" + run_id.encode()
        key = f"k-{run_id}"
        put_object_bytes(client, bucket, key, body)
        try:
            assert get_object_bytes(client, bucket, key) == body
            assert sha256_bytes(get_object_bytes(client, bucket, key)) == sha256_bytes(body)
        finally:
            delete_object(client, bucket, key)
            try:
                mms3.bucket_delete(bucket)
            except RuntimeError:
                pass
    finally:
        _cleanup_account_path(mms3, ssh_runner, admin_private_ip, name, path)
        step("Confirm account %s is gone from account list", name)
        assert name not in mms3.account_list()


def test_account_create_duplicate_rejected(
    mms3: MmS3,
    ssh_runner,
    admin_private_ip: str,
    filesystem_mount: str,
) -> None:
    """S3-TC-061: Duplicate account create is rejected.

    Objective: Creating the same account name twice fails.
    Prerequisites: Admin SSH; fresh ephemeral path.
    Validates: Second ``account create`` raises RuntimeError.
    Acceptance: Error on duplicate; cleanup deletes account/tree.
    """
    run_id = _run_id()
    name, uid, gid, _ = _ephemeral_account(run_id)
    path = f"{filesystem_mount.rstrip('/')}/s3-acc/{run_id}-dup"
    _prepare_account_path(mms3, ssh_runner, admin_private_ip, name, path)
    try:
        step("Create account %s once", name)
        mms3.account_create(name, uid=uid, gid=gid, new_buckets_path=path)
        step("Expect duplicate create of %s to fail", name)
        with pytest.raises(RuntimeError):
            mms3.account_create(name, uid=uid, gid=gid, new_buckets_path=path)
    finally:
        _cleanup_account_path(mms3, ssh_runner, admin_private_ip, name, path)


@pytest.mark.parametrize(
    "kwargs",
    [
        pytest.param(
            {"uid": 9501, "new_buckets_path": "/tmp"}, id="missing-gid"
        ),  # path fixed below
        pytest.param({"gid": 9501}, id="missing-uid-and-path"),
        pytest.param({"uid": 9501, "gid": 9501}, id="missing-path"),
    ],
)
def test_account_create_missing_required_flags_rejected(
    mms3: MmS3,
    filesystem_mount: str,
    kwargs: dict,
) -> None:
    """S3-TC-062: Incomplete account create flags are rejected.

    Objective: Missing uid/gid/path (parametrized) is rejected by mms3.
    Prerequisites: Admin SSH (no pre-created account).
    Validates: create raises RuntimeError or TypeError; name not in account list.
    Acceptance: Negative create does not leave an account.
    """
    run_id = _run_id()
    name = f"zyp-bad-{run_id}"
    call = dict(kwargs)
    if "new_buckets_path" in call and call["new_buckets_path"] == "/tmp":
        call["new_buckets_path"] = f"{filesystem_mount.rstrip('/')}/s3-acc/{run_id}-miss"
    step("Expect create %s with incomplete flags %s to fail", name, sorted(call))
    with pytest.raises((RuntimeError, TypeError)):
        mms3.account_create(name, **call)
    step("Confirm incomplete create did not leave account %s", name)
    assert name not in mms3.account_list()


@pytest.mark.parametrize(
    "uid,gid",
    [
        (-1, 9502),
        (9502, -1),
        (-5, -5),
    ],
)
def test_account_create_negative_uid_gid_rejected(
    mms3: MmS3,
    filesystem_mount: str,
    uid: int,
    gid: int,
) -> None:
    """S3-TC-063: Negative uid/gid values are rejected.

    Objective: Invalid numeric identity is not accepted.
    Prerequisites: Admin SSH.
    Validates: create raises RuntimeError for negative uid and/or gid.
    Acceptance: No account created.
    """
    run_id = _run_id()
    name = f"zyp-neg-{run_id}"
    path = f"{filesystem_mount.rstrip('/')}/s3-acc/{run_id}-neg"
    step("Expect create %s with uid=%s gid=%s to fail", name, uid, gid)
    with pytest.raises(RuntimeError):
        mms3.account_create(name, uid=uid, gid=gid, new_buckets_path=path)


def test_account_create_invalid_bucket_path_rejected(mms3: MmS3) -> None:
    """S3-TC-064: newBucketsPath outside GPFS is rejected.

    Objective: Account create with ``/tmp/...`` path fails.
    Prerequisites: Admin SSH.
    Validates: create raises RuntimeError.
    Acceptance: No account created for invalid path.
    """
    run_id = _run_id()
    name = f"zyp-path-{run_id}"
    bad_path = "/tmp/zypper-not-gpfs-" + run_id
    step("Expect create %s with non-GPFS path %s to fail", name, bad_path)
    with pytest.raises(RuntimeError):
        mms3.account_create(
            name,
            uid=9510,
            gid=9510,
            new_buckets_path=bad_path,
        )


def test_account_create_delete_recreate(
    mms3: MmS3,
    ssh_runner,
    admin_private_ip: str,
    filesystem_mount: str,
) -> None:
    """S3-TC-065: Delete then recreate the same account name.

    Objective: Account name can be reused after delete with a fresh FS path.
    Prerequisites: Admin SSH; ephemeral path cleared between delete and recreate.
    Validates: Second create returns parseable keys; account listed.
    Acceptance: Recreate succeeds; final cleanup removes account/tree.
    """
    run_id = _run_id()
    name, uid, gid, _ = _ephemeral_account(run_id, "-rc")
    path = f"{filesystem_mount.rstrip('/')}/s3-acc/{run_id}-rc"
    _prepare_account_path(mms3, ssh_runner, admin_private_ip, name, path)
    try:
        step("Create account %s", name)
        mms3.account_create(name, uid=uid, gid=gid, new_buckets_path=path)
        step("Delete account %s and confirm absent", name)
        mms3.account_delete(name)
        assert name not in mms3.account_list()
        # Drop leftover FS tree so second create is clean (mms3 owns mkdir/chown).
        step("Refresh path %s and recreate account %s", path, name)
        ensure_fresh_ephemeral_s3_path(ssh_runner, admin_private_ip, path)
        again = mms3.account_create(name, uid=uid, gid=gid, new_buckets_path=path)
        keys = parse_mms3_access_secret(again, account_name=name)
        assert len(keys.access_key) >= 16
        assert name in mms3.account_list(name)
    finally:
        _cleanup_account_path(mms3, ssh_runner, admin_private_ip, name, path)


def test_account_list_nonexistent_rejected_or_empty(mms3: MmS3) -> None:
    """S3-TC-066: List nonexistent account is empty or errors.

    Objective: Missing account names are not invented by list.
    Prerequisites: Admin SSH.
    Validates: RuntimeError OR listed text does not contain the missing name as a token.
    Acceptance: No false-positive account.
    """
    missing = f"zyp-missing-{_run_id()}"
    step("List nonexistent account %s (expect empty or error)", missing)
    try:
        out = mms3.account_list(missing)
    except RuntimeError:
        step("List raised RuntimeError for missing account (acceptable)")
        return
    assert missing not in out.split()


def test_account_list_by_uid_gid(
    mms3: MmS3,
    ssh_runner,
    admin_private_ip: str,
    filesystem_mount: str,
) -> None:
    """S3-TC-067: Account list filtered by uid:gid.

    Objective: ``mms3 account list <uid>:<gid>`` includes the created account.
    Prerequisites: Admin SSH; ephemeral account with known uid/gid.
    Validates: Account name appears in filtered list output.
    Acceptance: Filter match; cleanup removes account/tree.
    """
    run_id = _run_id()
    name, uid, gid, _ = _ephemeral_account(run_id, "-ug")
    path = f"{filesystem_mount.rstrip('/')}/s3-acc/{run_id}-ug"
    _prepare_account_path(mms3, ssh_runner, admin_private_ip, name, path)
    try:
        step("Create account %s and list by uid:gid %s:%s", name, uid, gid)
        mms3.account_create(name, uid=uid, gid=gid, new_buckets_path=path)
        listed = mms3.account_list(uid=uid, gid=gid)
        assert name in listed
    finally:
        _cleanup_account_path(mms3, ssh_runner, admin_private_ip, name, path)


def test_account_update_access_and_secret_keys(
    mms3: MmS3,
    ssh_runner,
    admin_private_ip: str,
    filesystem_mount: str,
    ces_addresses: tuple[str, ...],
    s3_port: int,
    s3_scheme: str,
) -> None:
    """S3-TC-068: Update access and secret keys.

    Objective: account update rotates keys; old credentials stop working.
    Prerequisites: Admin SSH; CES endpoint; ephemeral account.
    Validates: List shows new access key; old client fails; new client ListBuckets works.
    Acceptance: Key rotation enforced; cleanup removes account/tree.
    """
    run_id = _run_id()
    name, uid, gid, _ = _ephemeral_account(run_id, "-upd")
    path = f"{filesystem_mount.rstrip('/')}/s3-acc/{run_id}-upd"
    _prepare_account_path(mms3, ssh_runner, admin_private_ip, name, path)
    try:
        step("Create account %s and capture original keys", name)
        created = mms3.account_create(name, uid=uid, gid=gid, new_buckets_path=path)
        old = parse_mms3_access_secret(created, account_name=name)
        # Generate keys matching mms3 expectations (access ~20; secret exactly 40).
        new_access = f"ZY{uuid.uuid4().hex[:18].upper()}"
        new_secret = _mms3_secret_key()
        step("Rotate access/secret keys for account %s", name)
        mms3.account_update(name, access_key=new_access, secret_key=new_secret)
        listed = mms3.account_list(name)
        fresh = parse_mms3_access_secret(listed, account_name=name)
        assert fresh.access_key == new_access
        step("Confirm old keys fail and new keys ListBuckets")
        with pytest.raises(RuntimeError):
            build_s3_client_with_ces_fallback(
                ces_addresses=ces_addresses,
                port=s3_port,
                access_key=old.access_key,
                secret_key=old.secret_key,
                scheme=s3_scheme,
            )
        client, _ = build_s3_client_with_ces_fallback(
            ces_addresses=ces_addresses,
            port=s3_port,
            access_key=new_access,
            secret_key=new_secret,
            scheme=s3_scheme,
        )
        assert isinstance(list_buckets(client), list)
    finally:
        _cleanup_account_path(mms3, ssh_runner, admin_private_ip, name, path)


def test_account_update_new_buckets_path(
    mms3: MmS3,
    ssh_runner,
    admin_private_ip: str,
    filesystem_mount: str,
) -> None:
    """S3-TC-069: Update newBucketsPath.

    Objective: Account path can be moved via account update.
    Prerequisites: Admin SSH; two fresh ephemeral paths.
    Validates: account list for name contains path2 after update.
    Acceptance: Path updated; both trees cleaned in finally.
    """
    run_id = _run_id()
    name, uid, gid, _ = _ephemeral_account(run_id, "-np")
    path1 = f"{filesystem_mount.rstrip('/')}/s3-acc/{run_id}-np1"
    path2 = f"{filesystem_mount.rstrip('/')}/s3-acc/{run_id}-np2"
    _prepare_account_path(mms3, ssh_runner, admin_private_ip, name, path1)
    ensure_fresh_ephemeral_s3_path(ssh_runner, admin_private_ip, path2)
    try:
        step("Create account %s on path %s", name, path1)
        mms3.account_create(name, uid=uid, gid=gid, new_buckets_path=path1)
        step("Update newBucketsPath to %s", path2)
        try:
            mms3.account_update(name, new_buckets_path=path2, force=True)
        except RuntimeError:
            # Some releases prompt without --force support via SSH non-interactive.
            mms3.account_update(name, new_buckets_path=path2)
        listed = mms3.account_list(name)
        assert path2 in listed or path2.rstrip("/") in listed
    finally:
        _cleanup_account_path(mms3, ssh_runner, admin_private_ip, name, path1)
        try:
            remove_ephemeral_s3_tree(ssh_runner, admin_private_ip, path2)
        except (RuntimeError, ValueError):
            pass


def test_account_create_with_explicit_access_secret(
    mms3: MmS3,
    ssh_runner,
    admin_private_ip: str,
    filesystem_mount: str,
    ces_addresses: tuple[str, ...],
    s3_port: int,
    s3_scheme: str,
) -> None:
    """S3-TC-070: Create with explicit access/secret keys.

    Objective: Caller-supplied keys are stored and usable for API auth.
    Prerequisites: Admin SSH; CES endpoint; ephemeral path.
    Validates: Listed access key == supplied; ListBuckets with those keys works.
    Acceptance: Explicit keys work; cleanup removes account/tree.
    """
    run_id = _run_id()
    name, uid, gid, _ = _ephemeral_account(run_id, "-ak")
    path = f"{filesystem_mount.rstrip('/')}/s3-acc/{run_id}-ak"
    _prepare_account_path(mms3, ssh_runner, admin_private_ip, name, path)
    access = f"AK{uuid.uuid4().hex[:18].upper()}"
    secret = _mms3_secret_key()
    try:
        step("Create account %s with caller-supplied access key", name)
        mms3.account_create(
            name,
            uid=uid,
            gid=gid,
            new_buckets_path=path,
            access_key=access,
            secret_key=secret,
        )
        listed = parse_mms3_access_secret(mms3.account_list(name), account_name=name)
        assert listed.access_key == access
        step("Authenticate with supplied keys and ListBuckets")
        client, _ = build_s3_client_with_ces_fallback(
            ces_addresses=ces_addresses,
            port=s3_port,
            access_key=access,
            secret_key=secret,
            scheme=s3_scheme,
        )
        assert isinstance(list_buckets(client), list)
    finally:
        _cleanup_account_path(mms3, ssh_runner, admin_private_ip, name, path)


def test_account_create_invalid_access_key_rejected(
    mms3: MmS3,
    ssh_runner,
    admin_private_ip: str,
    filesystem_mount: str,
) -> None:
    """S3-TC-071: Invalid short access/secret keys are rejected.

    Objective: Obviously invalid key material fails account create.
    Prerequisites: Admin SSH; ephemeral path prepared.
    Validates: create raises RuntimeError for short keys.
    Acceptance: No usable account left after cleanup.
    """
    run_id = _run_id()
    name, uid, gid, _ = _ephemeral_account(run_id, "-badak")
    path = f"{filesystem_mount.rstrip('/')}/s3-acc/{run_id}-badak"
    _prepare_account_path(mms3, ssh_runner, admin_private_ip, name, path)
    try:
        step("Expect create %s with short access/secret keys to fail", name)
        with pytest.raises(RuntimeError):
            mms3.account_create(
                name,
                uid=uid,
                gid=gid,
                new_buckets_path=path,
                access_key="short",
                secret_key="also-too-short",
            )
    finally:
        _cleanup_account_path(mms3, ssh_runner, admin_private_ip, name, path)
