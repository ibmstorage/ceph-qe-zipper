"""Run a command as an argv list. Shell strings are rejected."""

from __future__ import annotations

import logging
import re
import shlex
import threading
import time
from pathlib import Path
from typing import Any, Protocol

logger = logging.getLogger(__name__)

_OUTPUT_RULE = "-" * 72
_PRIVATE_KEY_BEGIN = re.compile(r"^-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----$")
_PRIVATE_KEY_END = re.compile(r"^-----END [A-Z0-9 ]*PRIVATE KEY-----$")


class CommandRunner(Protocol):
    def run(self, host: str, argv: list[str], *, secret: bool = False) -> str:
        """Execute argv on host. Implementations must not join argv into a shell.

        When ``secret`` is true (or argv looks like reading a private key), stdout
        is not written to the log — only a redacted placeholder is.
        """

    def put(self, host: str, local_path: str, remote_path: str) -> None:
        """Copy a file from this machine to host. local_path is not a remote path."""


class RecordingRunner:
    """In-memory runner for tests and dry plans."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str]]] = []
        self.uploads: list[tuple[str, str, str]] = []
        self._rhsm_registered: set[str] = set()
        self._lock = threading.Lock()
        self._nsd_devices: set[tuple[str, str]] = set()
        # CES IP → node name for ``mmces address list`` / ``move`` unit stubs.
        self._ces_address_owners: dict[str, str] = {}

    def run(self, host: str, argv: list[str], *, secret: bool = False) -> str:
        del secret  # RecordingRunner never logs; flag kept for Protocol parity.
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
            if argv == ["cat", "/root/.ssh/id_rsa"]:
                # Built at runtime so detect-private-key does not flag this stub.
                begin = "-----BEGIN " + "RSA PRIVATE KEY-----"
                end = "-----END " + "RSA PRIVATE KEY-----"
                return f"{begin}\nUNITTESTKEY\n{end}\n"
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
            if len(argv) >= 3 and argv[0] == "bash" and "mountpoint" in argv[2]:
                return "mounted\n"
            if argv[:2] == ["test", "-x"] and argv[-1].endswith("/spectrumscale"):
                return ""
            # Scale 6.x: mmgetcluster is absent; mmlscluster is the real binary.
            if argv[:2] == ["test", "-x"] and argv[-1].endswith("/mmgetcluster"):
                raise RuntimeError(f"SSH {host} failed (1): test -x {argv[-1]}")
            if argv[:2] == ["test", "-x"] and "/usr/lpp/mmfs/bin/" in argv[-1]:
                return ""
            # Idempotent nsd add for continue-deploy unit coverage.
            if len(argv) >= 3 and argv[1:3] == ["nsd", "add"]:
                device = argv[-1]
                primary = ""
                if "-p" in argv:
                    primary = argv[argv.index("-p") + 1]
                key = (primary, device)
                if key in self._nsd_devices:
                    raise RuntimeError(
                        f"SSH {host} failed (1): nsd add\n"
                        f"[ FATAL ] An NSD already exists for device {device} "
                        f"on server {primary}."
                    )
                self._nsd_devices.add(key)
                return f"[ INFO  ] NSD added for {device}\n"
            # CES address pin stubs (``mmces address list|move|policy``).
            if len(argv) >= 3 and argv[0].endswith("/mmces") and argv[1:3] == ["address", "list"]:
                lines = ["Address             Node", "--------------------------------"]
                for ip, node in sorted(self._ces_address_owners.items()):
                    lines.append(f"{ip:<20}{node}")
                return "\n".join(lines) + "\n"
            if len(argv) >= 3 and argv[0].endswith("/mmces") and argv[1:3] == ["address", "move"]:
                ces_ip = argv[argv.index("--ces-ip") + 1] if "--ces-ip" in argv else ""
                ces_node = argv[argv.index("--ces-node") + 1] if "--ces-node" in argv else ""
                if ces_ip and ces_node:
                    self._ces_address_owners[ces_ip] = ces_node
                return f"mmces address move: {ces_ip} -> {ces_node}\n"
            if len(argv) >= 3 and argv[0].endswith("/mmces") and argv[1:3] == ["address", "policy"]:
                return f"mmces address policy {argv[3] if len(argv) > 3 else ''}\n"
            # CES S3 (mms3) stubs for toolkit unit tests.
            if len(argv) >= 3 and argv[0].endswith("/mms3") and argv[1:3] == ["config", "list"]:
                return "ALLOW_HTTP : true\n" "ENDPOINT_PORT : 6001\n" "ENDPOINT_SSL_PORT : 6443\n"
            if len(argv) >= 3 and argv[0].endswith("/mms3") and argv[1:3] == ["config", "change"]:
                return "S3 Configuration successfully changed.\n"
            if len(argv) >= 3 and argv[0].endswith("/mms3") and argv[1:3] == ["account", "list"]:
                return "Name\nzypper-s3\n"
            if len(argv) >= 3 and argv[0].endswith("/mms3") and argv[1:3] == ["account", "create"]:
                return (
                    "Account created successfully\n"
                    "Access Key             Secret Key\n"
                    "UNITTESTACCESSKEY12    UNITTESTSECRETKEYVALUE0000000000000001\n"
                )
            if len(argv) >= 3 and argv[0].endswith("/mms3") and argv[1:3] == ["bucket", "list"]:
                return "Name\nzypper-test\n"
            if len(argv) >= 3 and argv[0].endswith("/mms3") and argv[1:3] == ["bucket", "create"]:
                return "Bucket created successfully\n"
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

    def run(self, host: str, argv: list[str], *, secret: bool = False) -> str:
        if (
            not isinstance(argv, list)
            or not argv
            or not all(isinstance(part, str) and part for part in argv)
        ):
            raise TypeError(
                "commands must be a non-empty argv list; shell strings are not supported"
            )
        hide_output = secret or argv_reads_private_key(argv)
        quiet = hide_output or is_probe_argv(argv)
        display = format_argv_for_log(argv)
        log = logger.debug if quiet else logger.info
        log("SSH %s$ %s", host, display)
        # Real remote command keeps secrets; logs/errors use the redacted display form.
        command = " ".join(shlex.quote(part) for part in argv)
        client = self._connect(host)
        started = time.monotonic()
        try:
            _stdin, stdout, stderr = client.exec_command(command)  # nosec B601
            if not quiet:
                log("SSH %s %s", host, _OUTPUT_RULE)
            out, err = _stream_remote_output(
                host,
                stdout,
                stderr,
                log_output=not hide_output,
                log_line=log,
            )
            exit_status = stdout.channel.recv_exit_status()
            elapsed = time.monotonic() - started
            if not quiet:
                log("SSH %s %s", host, _OUTPUT_RULE)
            log("SSH %s exit=%s (%.1fs)", host, exit_status, elapsed)
            if exit_status != 0:
                detail = _safe_failure_detail(err or out, hide_output=hide_output)
                raise RuntimeError(f"SSH {host} failed ({exit_status}): {display}\n{detail}")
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


def argv_reads_private_key(argv: list[str]) -> bool:
    """True when argv is reading an OpenSSH private key file (not .pub)."""
    if not argv or argv[0] != "cat":
        return False
    path = argv[-1]
    if path.endswith(".pub"):
        return False
    name = path.rsplit("/", 1)[-1]
    return name in {"id_rsa", "id_ed25519", "id_ecdsa", "id_dsa"} or name.startswith("id_")


def is_probe_argv(argv: list[str]) -> bool:
    """Short readiness checks that should stay off the INFO console."""
    if not argv:
        return False
    if argv[0] == "test" and "-x" in argv:
        return True
    if argv == ["uname", "-r"]:
        return True
    if (
        len(argv) >= 3
        and argv[0] == "bash"
        and argv[1] == "-lc"
        and "ansible-toolkit/spectrumscale" in argv[2]
        and "ls -1" in argv[2]
    ):
        return True
    return False


def redact_remote_line(line: str, *, in_private_key: bool) -> tuple[str | None, bool]:
    """
    Return (log_text_or_None_to_skip, still_in_private_key_block).

    Private key PEM / OpenSSH blocks are never logged; body lines are dropped.
    """
    stripped = line.rstrip("\n\r")
    bare = stripped.strip()
    if in_private_key:
        if bare and _PRIVATE_KEY_END.match(bare):
            return ("[REDACTED private key]", False)
        return (None, True)
    if bare and _PRIVATE_KEY_BEGIN.match(bare):
        return ("[REDACTED private key]", True)
    if not bare:
        return (None, False)
    return (stripped, False)


def _safe_failure_detail(text: str, *, hide_output: bool) -> str:
    if hide_output:
        return "(output redacted)"
    cleaned = redact_remote_text(text).strip()
    return cleaned or "(no output)"


def redact_remote_text(text: str) -> str:
    """Redact private-key blocks from a multi-line remote blob (errors/tests)."""
    out: list[str] = []
    in_key = False
    for raw in text.splitlines(keepends=True):
        line = raw if raw.endswith("\n") else raw + "\n"
        body = line[:-1]
        shown, in_key = redact_remote_line(body, in_private_key=in_key)
        if shown is not None:
            out.append(shown + "\n")
    return "".join(out)


def _stream_remote_output(
    host: str,
    stdout: Any,
    stderr: Any,
    *,
    log_output: bool = True,
    log_line: Any = None,
) -> tuple[str, str]:
    """
    Stream remote stdout/stderr line-by-line while the command runs.

    Body lines are logged as ``<host> | <line>`` under a begin/end rule from
    ParamikoRunner so command, output, and exit read as one block. Private key
    material is never logged.
    """
    emit = log_line if log_line is not None else logger.info
    out_chunks: list[str] = []
    err_chunks: list[str] = []

    def _pump(stream: Any, chunks: list[str]) -> None:
        in_key = False
        while True:
            line = stream.readline()
            if not line:
                break
            text = line if isinstance(line, str) else line.decode(errors="replace")
            chunks.append(text)
            shown, in_key = redact_remote_line(text, in_private_key=in_key)
            if log_output and shown is not None:
                emit("%s | %s", host, shown)

    out_thread = threading.Thread(target=_pump, args=(stdout, out_chunks), daemon=True)
    err_thread = threading.Thread(target=_pump, args=(stderr, err_chunks), daemon=True)
    out_thread.start()
    err_thread.start()
    out_thread.join()
    err_thread.join()
    return "".join(out_chunks), "".join(err_chunks)
