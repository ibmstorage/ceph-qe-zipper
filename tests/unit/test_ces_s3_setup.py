"""CES S3 setup workflow idempotency."""

from __future__ import annotations

from helpers.ssh import RecordingRunner
from tests.unit.test_toolkit import _fill
from workflows.scale.ces_s3_setup import (
    account_exists,
    bucket_exists,
    parse_s3_config,
    parse_s3_port,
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
