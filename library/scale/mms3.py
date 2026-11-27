"""Documented ``mms3`` account/bucket/config verbs for CES S3 (NooBaa)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from helpers.ssh import CommandRunner, format_argv_short
from library.scale.exceptions import UnsupportedScaleCommand

_ACCESS_SECRET = re.compile(
    r"(?P<access>[A-Za-z0-9]{16,})\s+(?P<secret>[A-Za-z0-9/+]{20,})",
)

# mms3 often returns SSH exit 0 while printing a failure on stdout/stderr.
_MMS3_MUTATING = frozenset({"create", "update", "delete", "change", "restore"})
_MMS3_SOFT_FAIL = re.compile(
    r"(?i)(?:^|\n)\s*(?:Failed to (?:create|update|delete|list|change)|"
    r"Invalid Arguments\.|"
    r"(?:uid|gid) cannot be negative|"
    r"does not belong to a valid GPFS|"
    r"Account already exists|"
    r"Bucket already exists)",
)


@dataclass(frozen=True)
class S3AccountKeys:
    account_name: str
    access_key: str
    secret_key: str


def parse_mms3_access_secret(output: str, *, account_name: str = "") -> S3AccountKeys:
    """Extract Access Key / Secret Key pair from ``mms3 account create|list`` text."""
    text = output or ""
    for line in text.splitlines():
        if account_name and account_name not in line and "Access" not in line:
            pass
        match = _ACCESS_SECRET.search(line)
        if match:
            return S3AccountKeys(
                account_name=account_name,
                access_key=match.group("access"),
                secret_key=match.group("secret"),
            )
    match = _ACCESS_SECRET.search(text)
    if not match:
        raise RuntimeError(
            f"could not parse mms3 access/secret keys"
            f"{f' for {account_name}' if account_name else ''}:\n{text}"
        )
    return S3AccountKeys(
        account_name=account_name,
        access_key=match.group("access"),
        secret_key=match.group("secret"),
    )


def raise_if_mms3_failed(output: str, argv: list[str]) -> None:
    """Raise when mms3 printed a failure despite a zero SSH exit.

    ``mms3 account|bucket list`` of a missing name often prints
    ``Failed to list … Account does not exist`` with exit 0 — callers
    interpret that; only mutating verbs raise here.
    """
    if len(argv) < 3:
        return
    # argv: [binary, resource, verb, ...]
    verb = argv[2]
    if verb not in _MMS3_MUTATING:
        return
    text = (output or "").strip()
    if not text:
        return
    if _MMS3_SOFT_FAIL.search(text):
        raise RuntimeError(text)


def _invoke(
    runner: CommandRunner,
    host: str,
    argv: list[str],
    binary: str,
    *,
    action: str = "",
) -> str:
    if not argv or argv[0] != binary:
        raise UnsupportedScaleCommand(" ".join(argv))
    # Pass semantic context into SSH logging (verb + target), not SSH START/END chrome.
    headline = action.strip() or format_argv_short(argv)
    out = runner.run(host, argv, action=headline)
    raise_if_mms3_failed(out, argv)
    return out


class MmS3:
    """CES S3 administration via ``mms3``. Prefer an absolute ``binary`` after install."""

    def __init__(
        self,
        runner: CommandRunner,
        host: str,
        *,
        binary: str = "mms3",
    ) -> None:
        self._runner = runner
        self._host = host
        self._binary = binary or "mms3"

    def config_list(self) -> str:
        return _invoke(
            self._runner,
            self._host,
            [self._binary, "config", "list"],
            self._binary,
        )

    def config_change(self, *settings: str, force: bool = True) -> str:
        """Change S3 config (e.g. ``ALLOW_HTTP=true``). Restarts S3 on CES nodes.

        ``--force`` is on by default so non-interactive SSH does not hang on the
        ``[y|n]`` restart confirmation prompt.
        """
        if not settings or any("=" not in item for item in settings):
            raise UnsupportedScaleCommand("mms3 config change requires Option=Value settings")
        argv = [self._binary, "config", "change", *settings]
        if force:
            argv.append("--force")
        return _invoke(
            self._runner,
            self._host,
            argv,
            self._binary,
        )

    def config_backup(self) -> str:
        return _invoke(
            self._runner,
            self._host,
            [self._binary, "config", "backup"],
            self._binary,
        )

    def config_restore(self, backup_file: str) -> str:
        if not backup_file:
            raise UnsupportedScaleCommand("mms3 config restore requires a backup file path")
        return _invoke(
            self._runner,
            self._host,
            [self._binary, "config", "restore", backup_file],
            self._binary,
        )

    def account_list(
        self,
        account_name: str = "",
        *,
        uid: int | None = None,
        gid: int | None = None,
    ) -> str:
        argv = [self._binary, "account", "list"]
        if account_name:
            argv.append(account_name)
        elif uid is not None and gid is not None:
            argv.append(f"{uid}:{gid}")
        return _invoke(self._runner, self._host, argv, self._binary)

    def account_create(
        self,
        account_name: str,
        *,
        uid: int | None = None,
        gid: int | None = None,
        new_buckets_path: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        user_name: str | None = None,
    ) -> str:
        """
        Create an S3 account.

        Pass only the flags required for the scenario. Callers that omit required
        fields (negative tests) still go through argv so ``mms3`` can reject them.
        """
        if not account_name:
            raise UnsupportedScaleCommand("mms3 account create requires an account name")
        argv = [self._binary, "account", "create", account_name]
        if user_name:
            argv.extend(["--userName", user_name])
        if uid is not None:
            argv.extend(["--uid", str(uid)])
        if gid is not None:
            argv.extend(["--gid", str(gid)])
        if new_buckets_path is not None:
            argv.extend(["--newBucketsPath", new_buckets_path])
        if access_key is not None:
            argv.extend(["--accessKey", access_key])
        if secret_key is not None:
            argv.extend(["--secretKey", secret_key])
        return _invoke(self._runner, self._host, argv, self._binary)

    def account_update(
        self,
        account_name: str,
        *,
        access_key: str | None = None,
        secret_key: str | None = None,
        new_buckets_path: str | None = None,
        reset_key: bool = False,
        force: bool = False,
    ) -> str:
        if not account_name:
            raise UnsupportedScaleCommand("mms3 account update requires an account name")
        argv = [self._binary, "account", "update", account_name]
        if access_key is not None:
            argv.append(f"--accessKey={access_key}")
        if secret_key is not None:
            argv.append(f"--secretKey={secret_key}")
        if new_buckets_path is not None:
            argv.append(f"--newBucketsPath={new_buckets_path}")
        if reset_key:
            argv.append("--resetKey")
        if force:
            argv.append("--force")
        if len(argv) == 4:
            raise UnsupportedScaleCommand("mms3 account update requires at least one change flag")
        return _invoke(self._runner, self._host, argv, self._binary)

    def account_delete(self, account_name: str) -> str:
        if not account_name:
            raise UnsupportedScaleCommand("mms3 account delete requires an account name")
        return _invoke(
            self._runner,
            self._host,
            [self._binary, "account", "delete", account_name],
            self._binary,
        )

    def bucket_list(self, bucket_name: str = "") -> str:
        argv = [self._binary, "bucket", "list"]
        if bucket_name:
            argv.append(bucket_name)
        return _invoke(self._runner, self._host, argv, self._binary)

    def bucket_create(
        self,
        bucket_name: str,
        *,
        account_name: str,
        filesystem_path: str,
    ) -> str:
        if not bucket_name or not account_name or not filesystem_path.startswith("/"):
            raise UnsupportedScaleCommand(
                "mms3 bucket create requires name, account, and absolute filesystem path"
            )
        return _invoke(
            self._runner,
            self._host,
            [
                self._binary,
                "bucket",
                "create",
                bucket_name,
                "--accountName",
                account_name,
                "--filesystemPath",
                filesystem_path,
            ],
            self._binary,
        )

    def bucket_update(
        self,
        bucket_name: str,
        *,
        filesystem_path: str,
        force: bool = False,
    ) -> str:
        if not bucket_name or not filesystem_path.startswith("/"):
            raise UnsupportedScaleCommand(
                "mms3 bucket update requires name and absolute filesystem path"
            )
        argv = [
            self._binary,
            "bucket",
            "update",
            bucket_name,
            "--filesystemPath",
            filesystem_path,
        ]
        if force:
            argv.append("--force")
        return _invoke(self._runner, self._host, argv, self._binary)

    def bucket_delete(self, bucket_name: str, *, force: bool = False) -> str:
        if not bucket_name:
            raise UnsupportedScaleCommand("mms3 bucket delete requires a bucket name")
        argv = [self._binary, "bucket", "delete", bucket_name]
        if force:
            argv.append("--force")
        return _invoke(self._runner, self._host, argv, self._binary)
