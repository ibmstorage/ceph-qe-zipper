"""CES /etc/hosts helpers."""

from __future__ import annotations

from helpers.ssh import RecordingRunner
from workflows.scale.hosts import ces_host_lines, ensure_host_lines


def test_ces_host_lines_index_from_one() -> None:
    assert ces_host_lines(["10.0.0.10", "10.0.0.11"]) == [
        "10.0.0.10 ces-ip-1",
        "10.0.0.11 ces-ip-2",
    ]
    assert ces_host_lines(["", "  "]) == []


def test_ensure_host_lines_appends_idempotently() -> None:
    runner = RecordingRunner()
    ensure_host_lines(
        ["10.0.0.1", "10.0.0.2"],
        ["10.0.0.10 ces-ip-1"],
        runner,
    )
    assert len(runner.calls) == 2
    for _host, argv in runner.calls:
        assert argv[0] == "bash"
        joined = argv[2]
        assert "10.0.0.10 ces-ip-1" in joined
        assert "/etc/hosts" in joined
