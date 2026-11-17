"""SSH argv logging redacts secrets and formats consistently."""

from __future__ import annotations

from helpers.ssh import format_argv_for_log, redact_argv


def test_redact_password_and_activation_key() -> None:
    argv = [
        "subscription-manager",
        "register",
        "--username",
        "qe",
        "--password",
        "s3cret",
        "--force",
    ]
    assert redact_argv(argv) == [
        "subscription-manager",
        "register",
        "--username",
        "qe",
        "--password",
        "***",
        "--force",
    ]
    logged = format_argv_for_log(
        ["subscription-manager", "register", "--org", "1", "--activationkey", "KEY"]
    )
    assert "***" in logged
    assert "KEY" not in logged
    assert "--activationkey" in logged


def test_redact_equals_form() -> None:
    assert redact_argv(["tool", "--password=s3cret"]) == ["tool", "--password=***"]
