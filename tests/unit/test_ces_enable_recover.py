"""CES env-lock failure classification and protocol recovery."""

from __future__ import annotations

import pytest

from helpers.ssh import RecordingRunner
from tests.unit.test_toolkit import SCALE_BIN, _fill
from workflows.scale.ces_enable_recover import (
    is_ces_env_lock_failure,
    parse_enabled_protocols,
    recover_ces_protocols_after_lock,
)
from workflows.scale.toolkit import execute_toolkit

_LOCK_ERR = (
    "SSH 10.0.0.14 failed (1): spectrumscale deploy\n"
    'fatal: [n1]: FAILED! => {"cmd": "/usr/lpp/mmfs/bin/mmces service enable SMB"}\n'
    "mmcesop: Failed to obtain the local environment update lock.\n"
    "mmfsEnvLock      n3      113039   mmsdrquery\n"
    "mmces service enable: Command failed."
)


def test_is_ces_env_lock_failure_requires_enable_and_lock() -> None:
    assert is_ces_env_lock_failure(RuntimeError(_LOCK_ERR))
    assert not is_ces_env_lock_failure(RuntimeError("NSD already exists for device /dev/vdb"))
    assert not is_ces_env_lock_failure(
        RuntimeError("mmces service enable SMB\npackage install failed")
    )
    assert not is_ces_env_lock_failure(
        RuntimeError("Failed to obtain the local environment update lock.")
    )


def test_parse_enabled_protocols() -> None:
    text = "Enabled services: NFS SMB\nn1: NFS is running, SMB is running\n"
    assert parse_enabled_protocols(text) == {"nfs", "smb"}
    assert parse_enabled_protocols("Enabled services: S3\n") == {"s3"}
    assert parse_enabled_protocols("no enabled line") == set()


class _DeployLockThenRecoverRunner(RecordingRunner):
    """Fail the first spectrumscale deploy; then serve mmces recovery commands."""

    def __init__(self) -> None:
        super().__init__()
        self._deploy_failures = 0
        self._enabled: set[str] = {"nfs"}

    def run(self, host: str, argv: list[str], *, secret: bool = False) -> str:
        handled = self._recovery_response(argv)
        if handled is not None:
            if (
                not isinstance(argv, list)
                or not argv
                or not all(isinstance(part, str) and part for part in argv)
            ):
                raise TypeError(
                    "commands must be a non-empty argv list; shell strings are not supported"
                )
            with self._lock:
                self.calls.append((host, list(argv)))
            outcome, exc = handled
            if exc is not None:
                raise exc
            return outcome
        return super().run(host, argv, secret=secret)

    def _recovery_response(self, argv: list[str]) -> tuple[str, BaseException | None] | None:
        if len(argv) >= 2 and argv[0].endswith("/spectrumscale") and argv[1:] == ["deploy"]:
            self._deploy_failures += 1
            if self._deploy_failures == 1:
                return ("", RuntimeError(_LOCK_ERR))
            return ("", None)
        if argv[:2] == ["test", "-x"] and argv[-1].endswith("/mmcommon"):
            return ("", None)
        if len(argv) >= 2 and argv[0].endswith("/mmcommon") and argv[1] == "showlocks":
            return ("no locks\n", None)
        if len(argv) >= 3 and argv[0].endswith("/mmces") and argv[1:3] == ["service", "list"]:
            names = " ".join(sorted(p.upper() for p in self._enabled)) or "none"
            return (f"Enabled services: {names}\n", None)
        if len(argv) >= 4 and argv[0].endswith("/mmces") and argv[1:3] == ["service", "enable"]:
            self._enabled.add(argv[3].lower())
            return ("", None)
        return None


def test_toolkit_recovers_ces_env_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("workflows.scale.ces_enable_recover.time.sleep", lambda _s: None)
    spec = _fill()
    runner = _DeployLockThenRecoverRunner()
    execute_toolkit(spec, runner)
    enables = [
        call[1]
        for call in runner.calls
        if call[1][:3] == ["/usr/lpp/mmfs/bin/mmces", "service", "enable"]
    ]
    assert enables == [["/usr/lpp/mmfs/bin/mmces", "service", "enable", "SMB"]]
    deploys = [
        call[1]
        for call in runner.calls
        if call[1][:2] == [SCALE_BIN, "deploy"] and len(call[1]) == 2
    ]
    assert len(deploys) == 1


def test_recover_raises_when_protocol_still_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("workflows.scale.ces_enable_recover.time.sleep", lambda _s: None)

    class Stuck(RecordingRunner):
        def run(self, host: str, argv: list[str], *, secret: bool = False) -> str:
            if argv[:2] == ["test", "-x"] and "/usr/lpp/mmfs/bin/" in argv[-1]:
                return ""
            if len(argv) >= 3 and argv[0].endswith("/mmces") and argv[1:3] == ["service", "list"]:
                return "Enabled services: NFS\n"
            if len(argv) >= 4 and argv[0].endswith("/mmces") and argv[1:3] == ["service", "enable"]:
                raise RuntimeError(
                    "mmces service enable SMB\n"
                    "Failed to obtain the local environment update lock.\n"
                    "mmfsEnvLock held"
                )
            if len(argv) >= 2 and argv[0].endswith("/mmcommon"):
                return "mmfsEnvLock still held\n"
            return super().run(host, argv, secret=secret)

    spec = _fill()
    with pytest.raises(RuntimeError, match="still missing|failed after"):
        recover_ces_protocols_after_lock(
            spec,
            Stuck(),
            "10.0.0.14",
            original=RuntimeError(_LOCK_ERR),
        )
