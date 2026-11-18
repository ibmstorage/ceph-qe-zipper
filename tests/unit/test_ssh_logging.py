"""SSH argv logging redacts secrets and formats consistently."""

from __future__ import annotations

from helpers.ssh import (
    argv_reads_private_key,
    format_argv_for_log,
    is_probe_argv,
    redact_argv,
    redact_remote_line,
    redact_remote_text,
)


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


def test_argv_reads_private_key_not_pubkey() -> None:
    assert argv_reads_private_key(["cat", "/root/.ssh/id_rsa"])
    assert not argv_reads_private_key(["cat", "/root/.ssh/id_rsa.pub"])
    assert not argv_reads_private_key(["uname", "-r"])


def test_probe_argv_detection() -> None:
    assert is_probe_argv(["test", "-x", "/usr/lpp/mmfs/bin/mmgetcluster"])
    assert is_probe_argv(["uname", "-r"])
    assert is_probe_argv(
        [
            "bash",
            "-lc",
            "ls -1 /usr/lpp/mmfs/*/ansible-toolkit/spectrumscale 2>/dev/null | sort -V | tail -1",
        ]
    )
    assert not is_probe_argv(["dnf", "install", "-y", "nfs-utils"])


def test_redact_remote_private_key_block() -> None:
    begin = "-----BEGIN " + "OPENSSH PRIVATE KEY-----"
    end = "-----END " + "OPENSSH PRIVATE KEY-----"
    text = f"before\n{begin}\nAAAASECRETLINE\n{end}\nafter\n"
    redacted = redact_remote_text(text)
    assert "AAAASECRETLINE" not in redacted
    assert "[REDACTED private key]" in redacted
    assert "before" in redacted
    assert "after" in redacted


def test_redact_remote_line_state_machine() -> None:
    begin = "-----BEGIN " + "RSA PRIVATE KEY-----"
    shown, in_key = redact_remote_line(begin, in_private_key=False)
    assert shown == "[REDACTED private key]"
    assert in_key
    shown, in_key = redact_remote_line("unit-secret", in_private_key=True)
    assert shown is None
    assert in_key
