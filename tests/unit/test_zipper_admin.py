"""Unit tests for Zipper radosgw-admin helpers."""

from __future__ import annotations

import json

import pytest

from helpers.ssh import RecordingRunner
from library.zgw import testid_defaults as _testid
from library.zgw.admin import (
    RadosgwAdmin,
    ZipperUserKeys,
    parse_user_keys,
    radosgw_admin_from_zipper_info,
    random_access_key,
    random_secret_key,
)


def test_parse_user_keys_from_json() -> None:
    payload = {
        "user_id": "alice",
        "keys": [{"access_key": "AKIAEXAMPLEKEY0001", "secret_key": "h" * 40}],
    }
    keys = parse_user_keys(json.dumps(payload), uid="alice")
    assert keys == ZipperUserKeys(
        uid="alice",
        access_key="AKIAEXAMPLEKEY0001",
        secret_key="h" * 40,
    )


def test_parse_user_keys_from_text() -> None:
    text = "alice  AKIAEXAMPLEKEY0001  " + ("s" * 40)
    keys = parse_user_keys(text, uid="alice")
    assert keys.access_key == "AKIAEXAMPLEKEY0001"
    assert len(keys.secret_key) >= 20


def test_user_create_argv() -> None:
    calls: list[tuple[str, list[str]]] = []

    class _Runner(RecordingRunner):
        def run(self, host: str, argv: list[str], *, secret: bool = False, action: str = "") -> str:
            del secret, action
            calls.append((host, argv))
            return json.dumps(
                {
                    "user_id": "bob",
                    "keys": [
                        {
                            "access_key": "AKIAEXAMPLEKEY0002",
                            "secret_key": "t" * 40,
                        }
                    ],
                }
            )

    admin = RadosgwAdmin(
        _Runner(),
        "10.0.0.1",
        build_dir="/root/ceph-nsfs/build",
        src_dir="/root/ceph-nsfs",
        port=8000,
    )
    keys = admin.user_create(
        "bob",
        access_key="AKIAEXAMPLEKEY0002",
        secret_key="t" * 40,
    )
    assert keys.uid == "bob"
    assert keys.access_key == "AKIAEXAMPLEKEY0002"
    create = next(c for c in calls if "create" in c[1])
    assert "--uid=bob" in create[1]
    assert "--access-key=AKIAEXAMPLEKEY0002" in create[1]


def test_ensure_unix_user_rejects_negative() -> None:
    admin = RadosgwAdmin(
        RecordingRunner(),
        "10.0.0.1",
        build_dir="/root/ceph-nsfs/build",
    )
    with pytest.raises(ValueError):
        admin.ensure_unix_user(unix_name="bad", uid=-1, gid=1)


def test_radosgw_admin_from_zipper_info() -> None:
    admin = radosgw_admin_from_zipper_info(
        RecordingRunner(),
        {
            "host": "10.0.0.50",
            "src_dir": "/root/ceph-nsfs",
            "port": 8000,
            "access_key": "a" * 20,
            "secret_key": "b" * 40,
        },
    )
    assert admin.build_dir == "/root/ceph-nsfs/build"
    assert admin.conf == "/root/ceph-nsfs/build/ceph.conf"
    assert admin.port == 8000


def test_random_keys_lengths() -> None:
    assert len(random_access_key()) >= 16
    assert len(random_secret_key()) == 40


def test_testid_lab_defaults_assembled() -> None:
    assert len(_testid.testid_access_key()) >= 16
    assert len(_testid.testid_secret_key()) >= 20
    assert _testid.testid_access_key().startswith("0555")


def test_create_ephemeral_user_binds_then_creates_bucket_as_user() -> None:
    """Ephemeral bucket must be created with user keys (not testid)."""
    calls: list[list[str]] = []

    class _Runner(RecordingRunner):
        def run(self, host: str, argv: list[str], *, secret: bool = False, action: str = "") -> str:
            del host, secret, action
            calls.append(list(argv))
            if argv and argv[0].endswith("radosgw-admin") and "create" in argv:
                return json.dumps(
                    {
                        "user_id": "zyp-ephem",
                        "keys": [
                            {
                                "access_key": "AKIAEXAMPLEKEY0003",
                                "secret_key": "u" * 40,
                            }
                        ],
                    }
                )
            return "bound zyp-ephem -> 9300 bucket=ephem-bkt"

    admin = RadosgwAdmin(
        _Runner(),
        "10.0.0.1",
        build_dir="/root/ceph-nsfs/build",
        src_dir="/root/ceph-nsfs",
        port=8000,
        fixture_access_key=_testid.testid_access_key(),
        fixture_secret_key=_testid.testid_secret_key(),
    )
    keys = admin.create_ephemeral_user(
        uid="zyp-ephem",
        posix_uid=9300,
        access_key="AKIAEXAMPLEKEY0003",
        secret_key="u" * 40,
        bind_bucket="ephem-bkt",
    )
    assert keys.access_key == "AKIAEXAMPLEKEY0003"
    bind = next(c for c in calls if any("python3 -c" in part for part in c))
    script = " ".join(bind)
    assert "AKIAEXAMPLEKEY0003" in script
    assert "ephem-bkt" in script
    assert _testid.testid_access_key() in script
