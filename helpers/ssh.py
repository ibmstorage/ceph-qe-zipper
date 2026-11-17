"""Run a command as an argv list. Shell strings are rejected."""

from __future__ import annotations

import logging
import shlex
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

    def run(self, host: str, argv: list[str]) -> str:
        if (
            not isinstance(argv, list)
            or not argv
            or not all(isinstance(part, str) and part for part in argv)
        ):
            raise TypeError(
                "commands must be a non-empty argv list; shell strings are not supported"
            )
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
        return ""

    def put(self, host: str, local_path: str, remote_path: str) -> None:
        if not host or not local_path or not remote_path:
            raise ValueError("put requires host, local_path, and remote_path")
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
        client = self._connect(host)
        try:
            command = " ".join(shlex.quote(part) for part in argv)
            _stdin, stdout, stderr = client.exec_command(command)  # nosec B601
            exit_status = stdout.channel.recv_exit_status()
            out = str(stdout.read().decode())
            err = str(stderr.read().decode())
            if exit_status != 0:
                raise RuntimeError(f"SSH {host} failed ({exit_status}): {command}\n{err or out}")
            return out
        finally:
            client.close()

    def put(self, host: str, local_path: str, remote_path: str) -> None:
        local = Path(local_path).expanduser()
        if not local.is_file():
            raise FileNotFoundError(f"installer file not found: {local}")
        client = self._connect(host)
        try:
            sftp = client.open_sftp()
            try:
                sftp.put(str(local), remote_path)
            finally:
                sftp.close()
        finally:
            client.close()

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
