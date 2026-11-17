"""Run a command as an argv list. Shell strings are rejected."""

from __future__ import annotations

import logging
import shlex
import threading
from pathlib import Path
from typing import Any, Protocol

logger = logging.getLogger(__name__)


class CommandRunner(Protocol):
    def run(self, host: str, argv: list[str]) -> str:
        """Execute argv on host. Implementations must not join argv into a shell."""

    def put(self, host: str, local_path: str, remote_path: str) -> None:
        """Copy a file from this machine to host. local_path is not a remote path."""


class RecordingRunner:
    """In-memory runner for tests and dry plans."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str]]] = []
        self.uploads: list[tuple[str, str, str]] = []
        self._rhsm_registered: set[str] = set()
        self._lock = threading.Lock()

    def run(self, host: str, argv: list[str]) -> str:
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
            if argv == ["uname", "-r"]:
                return "5.14.0-570.el9"
            if argv == ["cat", "/root/.ssh/id_rsa.pub"]:
                return "ssh-rsa AAAATEST unit@test"
            if argv[:2] == ["subscription-manager", "register"]:
                self._rhsm_registered.add(host)
                return "The system has been registered\n"
            if argv[:2] == ["subscription-manager", "identity"]:
                if host in self._rhsm_registered:
                    return "system identity: unit-test\n"
                raise RuntimeError("This system is not yet registered.")
            if argv[:3] == ["subscription-manager", "repos", "--list-enabled"]:
                return (
                    "Repo ID: rhel-9-for-x86_64-baseos-rpms\n"
                    "Repo ID: rhel-9-for-x86_64-appstream-rpms\n"
                    "Repo ID: codeready-builder-for-rhel-9-x86_64-rpms\n"
                )
            if len(argv) >= 3 and argv[0] == "bash" and "yum.repos.d" in argv[2]:
                return "/etc/yum.repos.d/redhat.repo\n"
            if len(argv) >= 3 and argv[0] == "bash" and "ansible-toolkit/spectrumscale" in argv[2]:
                return "/usr/lpp/mmfs/6.0.1.2/ansible-toolkit/spectrumscale\n"
            if argv[:2] == ["test", "-x"] and argv[-1].endswith("/spectrumscale"):
                return ""
            if argv[:2] == ["test", "-x"] and "/usr/lpp/mmfs/bin/" in argv[-1]:
                return ""
            return ""

    def put(self, host: str, local_path: str, remote_path: str) -> None:
        if not host or not local_path or not remote_path:
            raise ValueError("put requires host, local_path, and remote_path")
        with self._lock:
            self.uploads.append((host, local_path, remote_path))


class ParamikoRunner:
    """SSH runner using a private key. Commands are passed as argv lists."""

    def __init__(self, private_key_path: str, username: str = "root") -> None:
        path = Path(private_key_path).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"SSH private key not found: {path}")
        self._key_path = str(path)
        self._username = username

    def run(self, host: str, argv: list[str]) -> str:
        if (
            not isinstance(argv, list)
            or not argv
            or not all(isinstance(part, str) and part for part in argv)
        ):
            raise TypeError(
                "commands must be a non-empty argv list; shell strings are not supported"
            )
        display = format_argv_for_log(argv)
        logger.info("SSH %s$ %s", host, display)
        # Real remote command keeps secrets; logs/errors use the redacted display form.
        command = " ".join(shlex.quote(part) for part in argv)
        client = self._connect(host)
        try:
            _stdin, stdout, stderr = client.exec_command(command)  # nosec B601
            exit_status = stdout.channel.recv_exit_status()
            out = str(stdout.read().decode())
            err = str(stderr.read().decode())
            if exit_status != 0:
                raise RuntimeError(f"SSH {host} failed ({exit_status}): {display}\n{err or out}")
            _log_remote_result(host, exit_status, out, err)
            return out
        finally:
            client.close()

    def put(self, host: str, local_path: str, remote_path: str) -> None:
        local = Path(local_path).expanduser()
        if not local.is_file():
            raise FileNotFoundError(f"installer file not found: {local}")
        logger.info(
            "SFTP %s$ put %s -> %s (%s bytes)",
            host,
            local,
            remote_path,
            local.stat().st_size,
        )
        client = self._connect(host)
        try:
            sftp = client.open_sftp()
            try:
                sftp.put(str(local), remote_path)
            finally:
                sftp.close()
        finally:
            client.close()
        logger.info("SFTP %s: put ok -> %s", host, remote_path)

    def _connect(self, host: str) -> Any:
        import paramiko  # type: ignore[import-untyped]

        client = paramiko.SSHClient()
        # Lab VSIs are ephemeral; host keys are not pinned between redeploys.
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())  # nosec B507
        client.connect(
            hostname=host,
            username=self._username,
            key_filename=self._key_path,
            timeout=30,
            allow_agent=True,
            look_for_keys=True,
        )
        return client


# INFO logs the last N lines; -v / DEBUG logs the full stream (can be large for dnf).
_RESULT_LINE_CAP = 80
_RESULT_CHAR_CAP = 16_000

# Values after these flags (or flag=value) must never appear in logs or error strings.
_SECRET_FLAGS = frozenset(
    {
        "--password",
        "--activationkey",
        "--activation-key",
        "--token",
        "--secret",
    }
)


def redact_argv(argv: list[str]) -> list[str]:
    """Copy argv with secret flag values replaced by ***."""
    redacted: list[str] = []
    hide_next = False
    for part in argv:
        if hide_next:
            redacted.append("***")
            hide_next = False
            continue
        if "=" in part and part.startswith("--"):
            flag, _, value = part.partition("=")
            if flag in _SECRET_FLAGS and value:
                redacted.append(f"{flag}=***")
                continue
        if part in _SECRET_FLAGS:
            redacted.append(part)
            hide_next = True
            continue
        redacted.append(part)
    return redacted


def format_argv_for_log(argv: list[str]) -> str:
    """Shell-quoted argv suitable for logs (secrets redacted)."""
    return " ".join(shlex.quote(part) for part in redact_argv(argv))


def _log_remote_result(host: str, exit_status: int, out: str, err: str) -> None:
    """Log every successful command the same way: exit code, then stdout/stderr."""
    logger.info("SSH %s: exit=%s", host, exit_status)
    full = logger.isEnabledFor(logging.DEBUG)
    combined = out or ""
    err_text = err or ""
    if combined.strip():
        body = combined if full else _tail_block(combined)
        label = "stdout" if full else "stdout (tail; use -v for full)"
        logger.info("SSH %s %s:\n%s", host, label, body.rstrip())
    else:
        logger.info("SSH %s stdout: (empty)", host)
    if err_text.strip():
        body = err_text if full else _tail_block(err_text)
        label = "stderr" if full else "stderr (tail; use -v for full)"
        logger.info("SSH %s %s:\n%s", host, label, body.rstrip())
    elif err_text:
        logger.info("SSH %s stderr: (empty)", host)


def _tail_block(text: str) -> str:
    lines = text.splitlines()
    if len(text) <= _RESULT_CHAR_CAP and len(lines) <= _RESULT_LINE_CAP:
        return text.rstrip()
    clipped = text if len(text) <= _RESULT_CHAR_CAP else text[-_RESULT_CHAR_CAP:]
    clipped_lines = clipped.splitlines()
    if len(clipped_lines) > _RESULT_LINE_CAP:
        clipped_lines = clipped_lines[-_RESULT_LINE_CAP:]
    omitted = max(0, len(lines) - len(clipped_lines))
    prefix = f"... ({omitted} earlier lines omitted)\n" if omitted else "...\n"
    return prefix + "\n".join(clipped_lines)
