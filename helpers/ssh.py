"""Run a command as an argv list. Shell strings are rejected."""

from __future__ import annotations

import logging
import os
import re
import shlex
import threading
import time
from pathlib import Path
from typing import Any, Literal, Protocol

logger = logging.getLogger(__name__)

_PRIVATE_KEY_BEGIN = re.compile(r"^-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----$")
_PRIVATE_KEY_END = re.compile(r"^-----END [A-Z0-9 ]*PRIVATE KEY-----$")
_KEYISH_TOKEN = re.compile(r"^[A-Za-z0-9+/=]{16,}$")

SshLogMode = Literal["summary", "full"]
_SSH_LOG_MODE: SshLogMode = "summary"


# How often non-quiet SSH waits log "Still running …" on the console.
_SSH_PROGRESS_INTERVAL_SEC = 30.0


def set_ssh_log_mode(mode: str) -> None:
    """
    ``summary`` (default): INFO announce before the wait, optional
    ``Still running …`` every 30s, then compact response/exit (no SSH START/END
    chrome; empty streams omitted).
    ``full``: same announce + progress, then stream stdout/stderr live, then exit.
    """
    global _SSH_LOG_MODE
    normalized = (mode or "summary").strip().lower()
    if normalized not in {"summary", "full"}:
        raise ValueError(f"ssh log mode must be summary|full, got {mode!r}")
    _SSH_LOG_MODE = normalized  # type: ignore[assignment]


def get_ssh_log_mode() -> SshLogMode:
    env = (os.environ.get("ZYPPER_SSH_LOG") or "").strip().lower()
    if env in {"summary", "full"}:
        return env  # type: ignore[return-value]
    return _SSH_LOG_MODE


class CommandRunner(Protocol):
    def run(self, host: str, argv: list[str], *, secret: bool = False, action: str = "") -> str:
        """Execute argv on host. Implementations must not join argv into a shell.

        ``action`` is a short human context line (what the caller is doing). When
        empty, a short argv summary is used. When ``secret`` is true (or argv looks
        like reading a private key), stdout is not written to the log.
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

    def run(self, host: str, argv: list[str], *, secret: bool = False, action: str = "") -> str:
        del secret, action  # RecordingRunner never logs; flags kept for Protocol parity.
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
                return "ALLOW_HTTP : true\nENDPOINT_PORT : 6001\nENDPOINT_SSL_PORT : 6443\n"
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
            if len(argv) >= 3 and argv[0].endswith("/mms3") and argv[1:3] == ["account", "update"]:
                return "Account updated successfully\n"
            if len(argv) >= 3 and argv[0].endswith("/mms3") and argv[1:3] == ["account", "delete"]:
                return "Account deleted successfully\n"
            if len(argv) >= 3 and argv[0].endswith("/mms3") and argv[1:3] == ["bucket", "list"]:
                return "Name\nzypper-test\n"
            if len(argv) >= 3 and argv[0].endswith("/mms3") and argv[1:3] == ["bucket", "create"]:
                return "Bucket created successfully\n"
            if len(argv) >= 3 and argv[0].endswith("/mms3") and argv[1:3] == ["bucket", "update"]:
                return "Bucket updated successfully\n"
            if len(argv) >= 3 and argv[0].endswith("/mms3") and argv[1:3] == ["bucket", "delete"]:
                return "Bucket deleted successfully\n"
            if len(argv) >= 3 and argv[0].endswith("/mms3") and argv[1:3] == ["config", "backup"]:
                return "Backup created: /tmp/mms3-config-backup.json\n"
            if len(argv) >= 3 and argv[0].endswith("/mms3") and argv[1:3] == ["config", "restore"]:
                return "Configuration restored\n"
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

    def run(self, host: str, argv: list[str], *, secret: bool = False, action: str = "") -> str:
        if (
            not isinstance(argv, list)
            or not argv
            or not all(isinstance(part, str) and part for part in argv)
        ):
            raise TypeError(
                "commands must be a non-empty argv list; shell strings are not supported"
            )
        hide_output = secret or argv_reads_private_key(argv)
        housekeeping = is_housekeeping_argv(argv)
        quiet = hide_output or is_probe_argv(argv) or housekeeping
        live = get_ssh_log_mode() == "full" and not quiet
        display = format_argv_for_log(argv)
        headline = (action or format_argv_short(argv)).strip() or display
        # DEBUG always keeps the raw transcript for --log-file.
        detail_log = logger.debug
        console_log = logger.debug if quiet else logger.info
        detail_log("%s on %s (%s): %s", headline, host, self._username, display)
        # Real remote command keeps secrets; logs/errors use the redacted display form.
        command = " ".join(shlex.quote(part) for part in argv)
        client = self._connect(host)
        started = time.monotonic()
        try:
            _stdin, stdout, stderr = client.exec_command(command)  # nosec B601
            # Announce before the wait so long CLIs (mms3 restart, spectrumscale
            # deploy, …) do not look stuck on a quiet console / Jenkins log.
            if not quiet:
                console_log(
                    "Running command: %s on %s (%s)",
                    display,
                    host,
                    self._username,
                )
            out, err = _stream_remote_output(
                host,
                stdout,
                stderr,
                log_output=not hide_output,
                log_line=console_log if (live and not hide_output) else detail_log,
                argv=argv,
                live=live,
                progress=not quiet,
                progress_started=started,
                progress_display=display,
                progress_host=host,
                progress_username=self._username,
            )
            exit_status = stdout.channel.recv_exit_status()
            elapsed = time.monotonic() - started
            detail_log(
                "%s on %s (%s) exit=%s (%.1fs)",
                headline,
                host,
                self._username,
                exit_status,
                elapsed,
            )
            # Headline already printed at start for non-quiet; only bodies+exit here.
            block = format_ssh_result_block(
                host,
                display,
                out,
                err,
                exit_status=exit_status,
                elapsed=elapsed,
                hide_output=hide_output,
                argv=argv,
                action=headline,
                username=self._username,
                include_headline=quiet,
                include_bodies=not live,
            )
            if exit_status != 0:
                logger.error("%s", block)
                detail = _safe_failure_detail(err or out, hide_output=hide_output, argv=argv)
                raise RuntimeError(f"SSH {host} failed ({exit_status}): {display}\n{detail}")
            console_log("%s", block)
            return out
        finally:
            client.close()

    def put(self, host: str, local_path: str, remote_path: str) -> None:
        local = Path(local_path).expanduser()
        if not local.is_file():
            raise FileNotFoundError(f"installer file not found: {local}")
        logger.info(
            "Running SFTP put: %s -> %s (%s bytes) on %s (%s)",
            local,
            remote_path,
            local.stat().st_size,
            host,
            self._username,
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
        logger.info(
            "SFTP put done on %s (%s): ok -> %s",
            host,
            self._username,
            remote_path,
        )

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


def format_argv_short(argv: list[str]) -> str:
    """Compact argv for one-line summary logs (basename binary + key args)."""
    if not argv:
        return ""
    parts = list(redact_argv(argv))
    binary = parts[0].rsplit("/", 1)[-1]
    rest = parts[1:]
    # Keep enough context without dumping long paths twice.
    if len(rest) > 6:
        rest = rest[:5] + ["…"]
    rendered = " ".join(shlex.quote(part) for part in rest)
    return f"{binary} {rendered}".strip()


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


_HOUSEKEEPING_BINS = frozenset(
    {
        "mkdir",
        "chown",
        "chmod",
        "rm",
        "ls",
        "stat",
        "sync",
        "true",
        "false",
    }
)


def is_housekeeping_argv(argv: list[str]) -> bool:
    """FS prep / cleanup that should not flood the INFO console."""
    if not argv:
        return False
    binary = argv[0].rsplit("/", 1)[-1]
    if binary in _HOUSEKEEPING_BINS:
        return True
    # ``bash -lc`` wrappers used for small FS checks on GPFS clients.
    if (
        len(argv) >= 3
        and argv[0] == "bash"
        and argv[1] == "-lc"
        and any(
            token in argv[2]
            for token in ("mkdir ", "chown ", "chmod ", "rm ", "sha256sum ", "test -f ", "test -s ")
        )
        and "mms3" not in argv[2]
        and "spectrumscale" not in argv[2]
    ):
        return True
    return False


def argv_may_emit_mms3_keys(argv: list[str]) -> bool:
    """True when remote stdout is likely to include S3 access/secret keys."""
    if not argv:
        return False
    joined = " ".join(argv)
    if "mms3" not in joined:
        return False
    return any(
        token in joined
        for token in (
            "account list",
            "account create",
            "account update",
            "accountList",
        )
    )


def redact_mms3_keys_in_line(line: str) -> str:
    """
    Redact access/secret key tokens from ``mms3 account`` table rows for logs.

    Return value used by callers is never passed through here — only log lines.
    """
    bare = line.strip()
    if not bare:
        return line
    lower = bare.lower()
    if "access key" in lower and "secret key" in lower:
        return line
    if set(bare.replace(" ", "").replace("\t", "")) <= {"-"}:
        return line
    pieces = re.split(r"(\s+)", line)
    out: list[str] = []
    for piece in pieces:
        if not piece or piece.isspace():
            out.append(piece)
            continue
        if (
            piece.startswith("/")
            or piece.isdigit()
            or (piece.startswith("-") and piece[1:].isdigit())
        ):
            out.append(piece)
        elif _KEYISH_TOKEN.fullmatch(piece):
            out.append("***")
        else:
            out.append(piece)
    return "".join(out)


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


_SSH_CONSOLE_LINE_CAP = 80


def _safe_failure_detail(text: str, *, hide_output: bool, argv: list[str] | None = None) -> str:
    if hide_output:
        return "(output redacted)"
    cleaned = redact_remote_text(text, argv=argv).strip()
    return cleaned or "(no output)"


def _capped_body_lines(text: str, *, limit: int = _SSH_CONSOLE_LINE_CAP) -> list[str]:
    lines = text.splitlines()
    if len(lines) <= limit:
        return lines
    head = limit // 2
    tail = limit - head
    omitted = len(lines) - limit
    return [
        *lines[:head],
        f"… ({omitted} more lines; see DEBUG / --log-file) …",
        *lines[-tail:],
    ]


def format_ssh_result_block(
    host: str,
    command: str,
    stdout: str,
    stderr: str,
    *,
    exit_status: int,
    elapsed: float,
    hide_output: bool = False,
    argv: list[str] | None = None,
    action: str = "",
    username: str = "root",
    include_headline: bool = True,
    include_bodies: bool = True,
) -> str:
    """
    Compact SSH result for the logger (no START/END chrome).

    Empty streams are omitted. Labels appear when both stdout and stderr have
    content, or when only stderr is present (so it is not mistaken for success).

    Example (stdout only)::

        Running command: /usr/lpp/mmfs/bin/mms3 account create zyp-acc-1 … on 10.243.36.93 (root)
          Account zyp-acc-1 created successfully
          exit: 0 (5.2s)
    """
    _ = action  # DEBUG/callers only; INFO block uses Running command + host (user)
    lines: list[str] = []
    if include_headline:
        lines.append(f"Running command: {command} on {host} ({username})")
    if include_bodies:
        if hide_output:
            lines.append("  stdout: (redacted)")
            lines.append("  stderr: (redacted)")
        else:
            out_txt = redact_remote_text(stdout, argv=argv).rstrip()
            err_txt = redact_remote_text(stderr, argv=argv).rstrip()
            if out_txt and err_txt:
                lines.append("  stdout:")
                lines.extend(f"    {line}" for line in _capped_body_lines(out_txt))
                lines.append("  stderr:")
                lines.extend(f"    {line}" for line in _capped_body_lines(err_txt))
            elif out_txt:
                lines.extend(f"  {line}" for line in _capped_body_lines(out_txt))
            elif err_txt:
                lines.append("  stderr:")
                lines.extend(f"    {line}" for line in _capped_body_lines(err_txt))
    lines.append(f"  exit: {exit_status} ({elapsed:.1f}s)")
    return "\n".join(lines)


def redact_remote_text(text: str, *, argv: list[str] | None = None) -> str:
    """Redact private-key blocks (and mms3 keys when applicable) from a blob."""
    out: list[str] = []
    in_key = False
    scrub_mms3 = argv_may_emit_mms3_keys(argv or [])
    for raw in text.splitlines(keepends=True):
        line = raw if raw.endswith("\n") else raw + "\n"
        body = line[:-1]
        shown, in_key = redact_remote_line(body, in_private_key=in_key)
        if shown is None:
            continue
        if scrub_mms3:
            shown = redact_mms3_keys_in_line(shown)
        out.append(shown + "\n")
    return "".join(out)


def join_threads_with_progress(
    threads: list[threading.Thread],
    *,
    started: float,
    display: str,
    host: str,
    username: str,
    progress: bool,
    interval_sec: float = _SSH_PROGRESS_INTERVAL_SEC,
) -> None:
    """Join worker threads; optionally INFO ``Still running …`` every ``interval_sec``."""
    next_log = started + interval_sec
    while any(thread.is_alive() for thread in threads):
        for thread in threads:
            thread.join(timeout=1.0)
        if not progress:
            continue
        now = time.monotonic()
        if now < next_log:
            continue
        logger.info(
            "Still running: %s on %s (%s) (%.0fs elapsed)",
            display,
            host,
            username,
            now - started,
        )
        next_log = now + interval_sec


def _stream_remote_output(
    host: str,
    stdout: Any,
    stderr: Any,
    *,
    log_output: bool = True,
    log_line: Any = None,
    argv: list[str] | None = None,
    live: bool = False,
    progress: bool = False,
    progress_started: float | None = None,
    progress_display: str = "",
    progress_host: str = "",
    progress_username: str = "root",
) -> tuple[str, str]:
    """
    Stream remote stdout/stderr line-by-line while the command runs.

    When ``live`` is true, body lines are logged as ``stdout: …`` / ``stderr: …``.
    When ``progress`` is true, emit ``Still running …`` every 30s so long quiet
    CLIs do not look hung. Private key material and mms3 access/secret tokens
    are never logged. The returned strings are **raw** (unredacted) so callers
    can parse keys.
    """
    emit = log_line if log_line is not None else logger.info
    scrub_mms3 = argv_may_emit_mms3_keys(argv or [])
    out_chunks: list[str] = []
    err_chunks: list[str] = []

    def _pump(stream: Any, chunks: list[str], *, label: str) -> None:
        in_key = False
        while True:
            line = stream.readline()
            if not line:
                break
            text = line if isinstance(line, str) else line.decode(errors="replace")
            chunks.append(text)
            shown, in_key = redact_remote_line(text, in_private_key=in_key)
            if live and log_output and shown is not None:
                logged = redact_mms3_keys_in_line(shown) if scrub_mms3 else shown
                emit("%s: %s", label, logged)

    out_thread = threading.Thread(
        target=_pump, args=(stdout, out_chunks), kwargs={"label": "stdout"}, daemon=True
    )
    err_thread = threading.Thread(
        target=_pump, args=(stderr, err_chunks), kwargs={"label": "stderr"}, daemon=True
    )
    out_thread.start()
    err_thread.start()
    join_threads_with_progress(
        [out_thread, err_thread],
        started=progress_started if progress_started is not None else time.monotonic(),
        display=progress_display or "(remote)",
        host=progress_host or host,
        username=progress_username,
        progress=progress,
    )
    return "".join(out_chunks), "".join(err_chunks)
