"""CES S3 setup workflow idempotency."""

from __future__ import annotations

import pytest

from helpers.ssh import RecordingRunner
from tests.unit.test_toolkit import _fill
from workflows.scale.ces_s3_setup import (
    account_exists,
    bucket_exists,
    ensure_fresh_ephemeral_s3_path,
    is_ephemeral_s3_path,
    parse_s3_config,
    parse_s3_port,
    remove_ephemeral_s3_tree,
    setup_ces_s3,
)

_CFG_HTTP_OFF = """
ALLOW_HTTP : false
ENDPOINT_PORT : 6001
ENDPOINT_SSL_PORT : 6443
"""


def test_parse_s3_config_respects_allow_http() -> None:
    cfg = parse_s3_config(_CFG_HTTP_OFF)
    assert cfg.allow_http is False
    assert cfg.client_port == 6443
    assert cfg.scheme == "https"
    assert parse_s3_port(_CFG_HTTP_OFF) == 6443
    assert parse_s3_port("ALLOW_HTTP : true\nENDPOINT_PORT : 6001\n") == 6001


def test_parse_s3_port_defaults_when_allow_http_missing() -> None:
    # Without ALLOW_HTTP, treat as false → SSL client port.
    assert parse_s3_port("ENDPOINT_PORT : 6001\n") == 6443
    assert parse_s3_port("no port here") == 6443


def test_account_and_bucket_exists_helpers() -> None:
    assert account_exists("Name\nzypper-s3\n", "zypper-s3")
    assert not account_exists("Name\nother\n", "zypper-s3")
    assert bucket_exists("Name\nzypper-test\n", "zypper-test")
    # Soft-fail list text must not look like a present account.
    missing = "Failed to list account zyp-acc-deadbeef. Error: Account does not exist\n"
    assert not account_exists(missing, "zyp-acc-deadbeef")
    table = (
        " Name\t\tNew Buckets Path\tUid\tGid\n"
        "------\t\t-----------------\t---\t---\n"
        "zypper-s3\t/ibm/fs/s3\t9101\t9101\n"
    )
    assert account_exists(table, "zypper-s3")
    assert not account_exists(table, "zyp-acc-deadbeef")


def test_ephemeral_s3_path_markers() -> None:
    assert is_ephemeral_s3_path("/ibm/fs/s3-acc/abcd1234")
    assert is_ephemeral_s3_path("/ibm/fs/s3-scale/run1/zyp-sc-0")
    assert is_ephemeral_s3_path("/ibm/fs/s3-iso-deadbeef01")
    assert not is_ephemeral_s3_path("/ibm/fs/s3")
    assert not is_ephemeral_s3_path("/ibm/fs/s3/zypper-test")
    assert not is_ephemeral_s3_path("/tmp/evil")


def test_remove_ephemeral_refuses_deploy_root() -> None:
    runner = RecordingRunner()
    with pytest.raises(ValueError, match="non-ephemeral"):
        remove_ephemeral_s3_tree(runner, "10.0.0.1", "/ibm/fs/s3/zypper-test")
    assert runner.calls == []


def test_ensure_fresh_ephemeral_removes_tree() -> None:
    runner = RecordingRunner()
    path = "/ibm/fs/s3-scale/run99/zyp-sc-0"
    ensure_fresh_ephemeral_s3_path(runner, "10.0.0.1", path)
    assert any(call[1][:2] == ["rm", "-rf"] and path in call[1] for call in runner.calls)
    # Parent must exist so mms3 can create the leaf account directory.
    assert any(
        call[1][:2] == ["mkdir", "-p"] and call[1][-1] == "/ibm/fs/s3-scale/run99"
        for call in runner.calls
    )


def test_setup_ces_s3_idempotent_when_listed() -> None:
    spec = _fill()
    spec.ces.protocols = ("nfs", "smb", "s3")
    runner = RecordingRunner()
    result = setup_ces_s3(spec, runner, "10.0.0.14")
    assert result.account_name == "zypper-s3"
    assert result.bucket_name == "zypper-test"
    assert result.allow_http is True
    assert result.scheme == "http"
    assert result.port == 6001
    assert spec.resolved["s3"]["bucket_fs_path"].endswith("/s3/zypper-test")
    creates = [
        call[1]
        for call in runner.calls
        if len(call[1]) >= 3 and call[1][1:3] == ["account", "create"]
    ]
    assert creates == []
    chowns = [call[1] for call in runner.calls if call[1][:1] == ["chown"]]
    assert any(argv[1] == "-R" and argv[2] == "9101:9101" for argv in chowns)
