"""Documented ``mms3`` account/bucket/config verbs for CES S3 (NooBaa)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from helpers.ssh import CommandRunner
from library.scale.exceptions import UnsupportedScaleCommand

_ACCESS_SECRET = re.compile(
    r"(?P<access>[A-Za-z0-9]{16,})\s+(?P<secret>[A-Za-z0-9/+]{20,})",
)


@dataclass(frozen=True)
class S3AccountKeys:
    account_name: str
    access_key: str
    secret_key: str


def parse_mms3_access_secret(output: str, *, account_name: str = "") -> S3AccountKeys:
    """Extract Access Key / Secret Key pair from ``mms3 account create|list`` text."""
    text = output or ""
    # Prefer a line that also mentions the account when listing many.
    for line in text.splitlines():
        if account_name and account_name not in line and "Access" not in line:
            # Still allow key lines that are only the two tokens.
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


def _invoke(runner: CommandRunner, host: str, argv: list[str], binary: str) -> str:
    if not argv or argv[0] != binary:
        raise UnsupportedScaleCommand(" ".join(argv))
    return runner.run(host, argv)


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

    def config_change(self, *settings: str) -> str:
        """Change S3 config (e.g. ``ALLOW_HTTP=true``). Restarts S3 on CES nodes."""
        if not settings or any("=" not in item for item in settings):
            raise UnsupportedScaleCommand("mms3 config change requires Option=Value settings")
        return _invoke(
            self._runner,
            self._host,
            [self._binary, "config", "change", *settings],
            self._binary,
        )

    def account_list(self, account_name: str = "") -> str:
        argv = [self._binary, "account", "list"]
        if account_name:
            argv.append(account_name)
        return _invoke(self._runner, self._host, argv, self._binary)

    def account_create(
        self,
        account_name: str,
        *,
        uid: int,
        gid: int,
        new_buckets_path: str,
    ) -> str:
        if not account_name or not new_buckets_path.startswith("/"):
            raise UnsupportedScaleCommand("mms3 account create requires name and absolute path")
        return _invoke(
            self._runner,
            self._host,
            [
                self._binary,
                "account",
                "create",
                account_name,
                "--uid",
                str(uid),
                "--gid",
                str(gid),
                "--newBucketsPath",
                new_buckets_path,
            ],
            self._binary,
        )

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

    def bucket_delete(self, bucket_name: str) -> str:
        if not bucket_name:
            raise UnsupportedScaleCommand("mms3 bucket delete requires a bucket name")
        return _invoke(
            self._runner,
            self._host,
            [self._binary, "bucket", "delete", bucket_name],
            self._binary,
        )
