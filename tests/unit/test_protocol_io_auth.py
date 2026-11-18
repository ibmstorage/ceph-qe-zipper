"""Unit coverage for CES file-auth ensure before NFS export."""

from __future__ import annotations

import pytest

from framework.fixtures.protocol_io import ensure_file_userdefined_auth, file_auth_configured
from helpers.ssh import RecordingRunner


def test_file_auth_configured_detects_userdefined() -> None:
    out = (
        "FILE access configuration : USERDEFINED\n"
        "PARAMETERS               VALUES\n"
        "-------------------------------------------------\n"
        "OBJECT access not configured\n"
    )
    assert file_auth_configured(out) is True


def test_file_auth_configured_false_when_none() -> None:
    out = (
        "FILE access not configured\n"
        "PARAMETERS               VALUES\n"
        "-------------------------------------------------\n"
        "OBJECT access not configured\n"
    )
    assert file_auth_configured(out) is False


def test_ensure_file_userdefined_auth_creates_when_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = RecordingRunner()
    responses = iter(
        [
            "FILE access not configured\nOBJECT access not configured\n",
            "ok",
            "FILE access configuration : USERDEFINED\nOBJECT access not configured\n",
        ]
    )

    def _run(host: str, argv: list[str], **kwargs: object) -> str:
        runner.calls.append((host, list(argv)))
        return next(responses)

    monkeypatch.setattr(runner, "run", _run)
    monkeypatch.setattr(
        "framework.fixtures.protocol_io.resolve_mm_binary",
        lambda _r, _h, name: f"/usr/lpp/mmfs/bin/{name}",
    )
    ensure_file_userdefined_auth(runner, "10.0.0.1")
    assert runner.calls[1][1] == [
        "/usr/lpp/mmfs/bin/mmuserauth",
        "service",
        "create",
        "--data-access-method",
        "file",
        "--type",
        "userdefined",
    ]


def test_ensure_file_userdefined_auth_skips_when_present(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = RecordingRunner()

    def _run(host: str, argv: list[str], **kwargs: object) -> str:
        runner.calls.append((host, list(argv)))
        return "FILE access configuration : USERDEFINED\n"

    monkeypatch.setattr(runner, "run", _run)
    monkeypatch.setattr(
        "framework.fixtures.protocol_io.resolve_mm_binary",
        lambda _r, _h, name: f"/usr/lpp/mmfs/bin/{name}",
    )
    ensure_file_userdefined_auth(runner, "10.0.0.1")
    assert len(runner.calls) == 1
    assert runner.calls[0][1][-2:] == ["service", "list"]
