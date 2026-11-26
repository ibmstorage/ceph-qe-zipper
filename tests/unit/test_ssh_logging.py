"""SSH argv logging redacts secrets and formats consistently."""

from __future__ import annotations

import logging

from helpers.ssh import (
    argv_may_emit_mms3_keys,
    argv_reads_private_key,
    format_argv_for_log,
    format_argv_short,
    format_ssh_result_block,
    get_ssh_log_mode,
    is_housekeeping_argv,
    is_probe_argv,
    join_threads_with_progress,
    redact_argv,
    redact_mms3_keys_in_line,
    redact_remote_line,
    redact_remote_text,
    set_ssh_log_mode,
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


def test_housekeeping_argv_detection() -> None:
    assert is_housekeeping_argv(["mkdir", "-p", "/ibm/fs1/s3"])
    assert is_housekeeping_argv(["chown", "-R", "9101:9101", "/ibm/fs1/s3"])
    assert is_housekeeping_argv(["rm", "-rf", "/ibm/fs1/s3-acc/tmp"])
    assert is_housekeeping_argv(
        ["bash", "-lc", "mkdir -p /ibm/fs1/s3 && chown 9101:9101 /ibm/fs1/s3"]
    )
    assert not is_housekeeping_argv(
        ["/usr/lpp/mmfs/bin/mms3", "account", "list", "--account-name", "zypper"]
    )


def test_format_ssh_result_block_stdout_only_compact() -> None:
    block = format_ssh_result_block(
        "10.1.2.3",
        "/usr/lpp/mmfs/bin/mms3 account list",
        "acct-1\n",
        "",
        exit_status=0,
        elapsed=5.21,
        action="mms3 account list",
        username="root",
    )
    assert "----- SSH START" not in block
    assert "----- SSH END" not in block
    assert block.startswith(
        "Running command: /usr/lpp/mmfs/bin/mms3 account list on 10.1.2.3 (root)"
    )
    assert "  command:" not in block
    assert "  stdout:" not in block
    assert "  stderr:" not in block
    assert "  acct-1" in block
    assert "(empty)" not in block
    assert "  exit: 0 (5.2s)" in block


def test_format_ssh_result_block_stderr_only_labeled() -> None:
    block = format_ssh_result_block(
        "admin.lab",
        "false",
        "",
        "permission denied\n",
        exit_status=1,
        elapsed=0.4,
        username="scale",
    )
    assert block.startswith("Running command: false on admin.lab (scale)")
    assert "  stdout:" not in block
    assert "  stderr:" in block
    assert "    permission denied" in block
    assert "  exit: 1 (0.4s)" in block


def test_format_ssh_result_block_both_streams_labeled() -> None:
    block = format_ssh_result_block(
        "10.1.2.3",
        "mms3 account create z",
        "Account z created\n",
        "note: slow path\n",
        exit_status=0,
        elapsed=9.2,
    )
    assert "  stdout:" in block
    assert "    Account z created" in block
    assert "  stderr:" in block
    assert "    note: slow path" in block
    assert "  exit: 0 (9.2s)" in block


def test_format_ssh_result_block_empty_streams() -> None:
    block = format_ssh_result_block(
        "10.1.2.3",
        "true",
        "",
        "",
        exit_status=0,
        elapsed=0.1,
    )
    assert block == ("Running command: true on 10.1.2.3 (root)\n" "  exit: 0 (0.1s)")


def test_format_argv_short_truncates() -> None:
    short = format_argv_short(
        [
            "/usr/lpp/mmfs/bin/mms3",
            "account",
            "create",
            "--account-name",
            "a",
            "--uid",
            "1",
            "--gid",
            "1",
            "--new-buckets-path",
            "/p",
            "--fs-path",
            "/q",
        ]
    )
    assert short.startswith("mms3 ")
    assert "…" in short


def test_ssh_log_mode_roundtrip(monkeypatch) -> None:
    monkeypatch.delenv("ZYPPER_SSH_LOG", raising=False)
    previous = get_ssh_log_mode()
    try:
        set_ssh_log_mode("full")
        assert get_ssh_log_mode() == "full"
        set_ssh_log_mode("summary")
        assert get_ssh_log_mode() == "summary"
    finally:
        set_ssh_log_mode(previous)


def test_join_threads_with_progress_emits_still_running(caplog) -> None:
    import threading
    import time

    def _slow() -> None:
        time.sleep(0.35)

    thread = threading.Thread(target=_slow, daemon=True)
    started = time.monotonic()
    thread.start()
    with caplog.at_level(logging.INFO, logger="helpers.ssh"):
        join_threads_with_progress(
            [thread],
            started=started,
            display="mms3 config change ALLOW_HTTP=true --force",
            host="10.0.0.1",
            username="root",
            progress=True,
            interval_sec=0.1,
        )
    assert any("Still running:" in record.getMessage() for record in caplog.records)
    assert any("10.0.0.1" in record.getMessage() for record in caplog.records)


def test_mms3_key_redaction_in_log_lines() -> None:
    assert argv_may_emit_mms3_keys(
        ["/usr/lpp/mmfs/bin/mms3", "account", "list", "--account-name", "z"]
    )
    line = "zypper-s3   9101  9101  /ibm/fs1/s3  ABCdef0123456789xyz  SECRETkey0123456789abcd"
    redacted = redact_mms3_keys_in_line(line)
    assert "ABCdef0123456789xyz" not in redacted
    assert "SECRETkey0123456789abcd" not in redacted
    assert "***" in redacted
    assert "9101" in redacted
    blob = redact_remote_text(
        line + "\n",
        argv=["/usr/lpp/mmfs/bin/mms3", "account", "list"],
    )
    assert "SECRETkey0123456789abcd" not in blob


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


def test_configure_logging_file_is_debug(tmp_path, monkeypatch) -> None:
    from helpers.logging_setup import _CurrentStderrHandler, configure_logging

    log_path = tmp_path / "run.log"
    configure_logging(verbose=False, log_file=str(log_path), ssh_log="summary")
    assert get_ssh_log_mode() == "summary"
    root = logging.getLogger()
    file_handlers = [h for h in root.handlers if isinstance(h, logging.FileHandler)]
    assert file_handlers
    assert file_handlers[0].level == logging.DEBUG
    console = [
        h
        for h in root.handlers
        if isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler)
    ]
    assert console
    assert console[0].level == logging.INFO
    assert isinstance(console[0], _CurrentStderrHandler)


def test_current_stderr_handler_follows_sys_stderr(tmp_path, monkeypatch) -> None:
    """Console handler must not freeze the pre-capture stderr (pytest -s)."""
    import io
    import sys

    from helpers.logging_setup import configure_logging

    configure_logging(verbose=False, log_file=str(tmp_path / "run.log"))
    captured = io.StringIO()
    monkeypatch.setattr(sys, "stderr", captured)
    logging.getLogger("ceph-zypper.tests").info("banner-line")
    assert "banner-line" in captured.getvalue()


def test_cli_accepts_ssh_log() -> None:
    from cli.args import parse_args
    from framework.context.loader import ROOT

    ha = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces.yaml"
    args = parse_args(
        [
            "deploy",
            "--context",
            str(ha),
            "--env-name",
            "unit",
            "--dry-run",
            "--ssh-log",
            "full",
            "--installer-export",
            "nfs.lab.example:/export/scale",
        ]
    )
    assert args.ssh_log == "full"
