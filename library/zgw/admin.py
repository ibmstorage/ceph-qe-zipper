"""Zipper / ZGW account admin via ``radosgw-admin`` + NSFS identity bind.

Mirrors CES ``mms3`` account behaviors for Zipper live suites — not a wrapper
around ``mms3``.
"""

from __future__ import annotations

import json
import re
import shlex
import uuid
from dataclasses import dataclass
from typing import Any

from helpers.ssh import CommandRunner, format_argv_short

_ACCESS_SECRET = re.compile(
    r"(?P<access>[A-Za-z0-9]{16,})\s+(?P<secret>[A-Za-z0-9/+]{20,})",
)


@dataclass(frozen=True)
class ZipperUserKeys:
    uid: str
    access_key: str
    secret_key: str


def parse_user_keys(output: str, *, uid: str = "") -> ZipperUserKeys:
    """Extract access/secret from ``radosgw-admin user info|create`` JSON or text."""
    text = (output or "").strip()
    if not text:
        raise RuntimeError(f"empty radosgw-admin output{f' for {uid}' if uid else ''}")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = None
    if isinstance(data, dict):
        keys = data.get("keys") or []
        if isinstance(keys, list) and keys:
            first = keys[0]
            if isinstance(first, dict):
                access = str(first.get("access_key") or "")
                secret = str(first.get("secret_key") or "")
                if access and secret:
                    return ZipperUserKeys(
                        uid=str(data.get("user_id") or uid),
                        access_key=access,
                        secret_key=secret,
                    )
    for line in text.splitlines():
        match = _ACCESS_SECRET.search(line)
        if match:
            return ZipperUserKeys(
                uid=uid,
                access_key=match.group("access"),
                secret_key=match.group("secret"),
            )
    match = _ACCESS_SECRET.search(text)
    if not match:
        raise RuntimeError(
            f"could not parse radosgw-admin keys"
            f"{f' for {uid}' if uid else ''}:\n{text}"
        )
    return ZipperUserKeys(
        uid=uid,
        access_key=match.group("access"),
        secret_key=match.group("secret"),
    )


def _raise_if_admin_failed(output: str, argv: list[str]) -> None:
    text = (output or "").strip()
    if not text:
        return
    lower = text.lower()
    # radosgw-admin often prints ERROR: … with non-zero exit already raised by SSH;
    # also catch soft failures that slip through.
    if "error:" in lower or "errno" in lower or "already exists" in lower:
        # "already exists" on create is a real failure for duplicate tests.
        if any(part in {"user", "create", "rm", "modify", "key"} for part in argv):
            if "error" in lower or "already exists" in lower or "no such" in lower:
                raise RuntimeError(text)


class RadosgwAdmin:
    """Remote ``radosgw-admin`` against a Zipper build tree on the GPFS client."""

    def __init__(
        self,
        runner: CommandRunner,
        host: str,
        *,
        build_dir: str,
        src_dir: str = "",
        conf: str = "",
        port: int = 8000,
        fixture_access_key: str = "",
        fixture_secret_key: str = "",
    ) -> None:
        if not build_dir.strip():
            raise ValueError("build_dir is required")
        self._runner = runner
        self._host = host
        self.build_dir = build_dir.rstrip("/")
        self.src_dir = (src_dir or "").rstrip("/") or self.build_dir.rsplit("/", 1)[0]
        self.conf = conf.strip() or f"{self.build_dir}/ceph.conf"
        self.port = int(port)
        self.fixture_access_key = fixture_access_key
        self.fixture_secret_key = fixture_secret_key
        self._admin_bin = f"{self.build_dir}/bin/radosgw-admin"

    def _invoke(self, argv: list[str], *, action: str = "") -> str:
        headline = action.strip() or format_argv_short(argv)
        out = self._runner.run(self._host, argv, action=headline)
        _raise_if_admin_failed(out, argv)
        return out

    def _admin_argv(self, *args: str) -> list[str]:
        return [self._admin_bin, "-c", self.conf, *args]

    def user_info(self, uid: str) -> str:
        if not uid:
            raise ValueError("uid is required")
        return self._invoke(
            self._admin_argv("user", "info", f"--uid={uid}", "--format=json"),
            action=f"radosgw-admin user info {uid}",
        )

    def user_list(self) -> str:
        return self._invoke(
            self._admin_argv("user", "list", "--format=json"),
            action="radosgw-admin user list",
        )

    def user_exists(self, uid: str) -> bool:
        try:
            listed = self.user_list()
        except RuntimeError:
            return False
        try:
            data = json.loads(listed)
            if isinstance(data, list):
                return uid in {str(item) for item in data}
        except json.JSONDecodeError:
            pass
        return uid in listed.split()

    def user_create(
        self,
        uid: str,
        *,
        display_name: str = "",
        access_key: str | None = None,
        secret_key: str | None = None,
    ) -> ZipperUserKeys:
        if not uid:
            raise ValueError("uid is required")
        if access_key is not None and len(access_key) < 16:
            raise RuntimeError(f"access_key too short ({len(access_key)} < 16)")
        if secret_key is not None and len(secret_key) < 20:
            raise RuntimeError(f"secret_key too short ({len(secret_key)} < 20)")
        argv = self._admin_argv(
            "user",
            "create",
            f"--uid={uid}",
            f"--display-name={display_name or uid}",
            "--format=json",
        )
        if access_key is not None:
            argv.append(f"--access-key={access_key}")
        if secret_key is not None:
            argv.append(f"--secret-key={secret_key}")
        out = self._invoke(argv, action=f"radosgw-admin user create {uid}")
        try:
            return parse_user_keys(out, uid=uid)
        except RuntimeError:
            return parse_user_keys(self.user_info(uid), uid=uid)

    def user_rm(self, uid: str, *, purge_data: bool = True) -> str:
        if not uid:
            raise ValueError("uid is required")
        argv = self._admin_argv("user", "rm", f"--uid={uid}")
        if purge_data:
            argv.append("--purge-data")
        return self._invoke(argv, action=f"radosgw-admin user rm {uid}")

    def key_create(
        self,
        uid: str,
        *,
        access_key: str,
        secret_key: str,
    ) -> ZipperUserKeys:
        if not uid or not access_key or not secret_key:
            raise ValueError("uid, access_key, and secret_key are required")
        out = self._invoke(
            self._admin_argv(
                "key",
                "create",
                f"--uid={uid}",
                f"--access-key={access_key}",
                f"--secret-key={secret_key}",
                "--format=json",
            ),
            action=f"radosgw-admin key create {uid}",
        )
        try:
            return parse_user_keys(out, uid=uid)
        except RuntimeError:
            return ZipperUserKeys(uid=uid, access_key=access_key, secret_key=secret_key)

    def key_rm(self, uid: str, *, access_key: str) -> str:
        if not uid or not access_key:
            raise ValueError("uid and access_key are required")
        return self._invoke(
            self._admin_argv("key", "rm", f"--uid={uid}", f"--access-key={access_key}"),
            action=f"radosgw-admin key rm {uid}",
        )

    def ensure_unix_user(self, *, unix_name: str, uid: int, gid: int) -> None:
        """Create local Unix user/group for NSFS impersonation (lab)."""
        if uid < 0 or gid < 0:
            raise ValueError(f"uid/gid must be non-negative, got {uid}:{gid}")
        if not unix_name:
            raise ValueError("unix_name is required")
        group = f"zgw{gid}"
        script = (
            f"getent group {shlex.quote(group)} >/dev/null || "
            f"groupadd -g {gid} {shlex.quote(group)}; "
            f"getent passwd {shlex.quote(unix_name)} >/dev/null || "
            f"useradd -u {uid} -g {gid} -M -N -s /sbin/nologin {shlex.quote(unix_name)} || true"
        )
        self._invoke(["bash", "-lc", script], action=f"ensure unix user {unix_name} {uid}:{gid}")

    def bind_posix_identity(
        self,
        *,
        s3_uid: str,
        posix_uid: int,
        access_key: str,
        secret_key: str,
        bucket_name: str = "",
    ) -> str:
        """Bind S3 uid → POSIX uid via ``nsfs-impersonate-fixture.py`` (lab)."""
        fix = f"{self.src_dir}/src/script/rgw/nsfs-impersonate-fixture.py"
        bucket = bucket_name or f"zgw-{s3_uid}"
        # Fixture talks to local beast; use 127.0.0.1 on the Zipper host.
        argv = [
            "python3",
            fix,
            "127.0.0.1",
            str(self.port),
            access_key,
            secret_key,
            bucket,
            s3_uid,
            str(posix_uid),
        ]
        return self._invoke(
            argv,
            action=f"nsfs bind identity {s3_uid}→{posix_uid}",
        )

    def ensure_user_absent(self, uid: str) -> None:
        if not uid:
            return
        try:
            if self.user_exists(uid):
                self.user_rm(uid)
        except RuntimeError:
            pass

    def create_ephemeral_user(
        self,
        *,
        uid: str,
        posix_uid: int,
        posix_gid: int | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        bind_bucket: str = "",
        unix_name: str = "",
    ) -> ZipperUserKeys:
        """Create Unix user + radosgw user + bind POSIX identity for IO."""
        gid = posix_gid if posix_gid is not None else posix_uid
        if posix_uid < 0 or gid < 0:
            raise ValueError(f"posix uid/gid must be non-negative, got {posix_uid}:{gid}")
        uname = unix_name or f"zgw{posix_uid}"
        self.ensure_unix_user(unix_name=uname, uid=posix_uid, gid=gid)
        keys = self.user_create(
            uid,
            access_key=access_key,
            secret_key=secret_key,
        )
        self.bind_posix_identity(
            s3_uid=uid,
            posix_uid=posix_uid,
            access_key=keys.access_key,
            secret_key=keys.secret_key,
            bucket_name=bind_bucket or f"zgw-{uid}",
        )
        return keys


def radosgw_admin_from_zipper_info(
    runner: CommandRunner,
    zipper_info: dict[str, Any],
) -> RadosgwAdmin:
    """Build ``RadosgwAdmin`` from run.yaml ``zgw`` (or legacy ``zipper``) block."""
    host = str(zipper_info.get("host") or "").strip()
    if not host:
        raise ValueError("zgw.host is empty")
    src_dir = str(zipper_info.get("src_dir") or "/root/ceph-nsfs")
    build_dir = str(zipper_info.get("build_dir") or f"{src_dir.rstrip('/')}/build")
    conf = str(zipper_info.get("conf") or f"{build_dir.rstrip('/')}/ceph.conf")
    port = int(zipper_info.get("port") or 8000)
    return RadosgwAdmin(
        runner,
        host,
        build_dir=build_dir,
        src_dir=src_dir,
        conf=conf,
        port=port,
        fixture_access_key=str(zipper_info.get("access_key") or ""),
        fixture_secret_key=str(zipper_info.get("secret_key") or ""),
    )


def random_access_key() -> str:
    return f"AK{uuid.uuid4().hex[:18].upper()}"


def random_secret_key() -> str:
    """40-char alphanumeric secret suitable for SigV4 labs."""
    return uuid.uuid4().hex + uuid.uuid4().hex[:8]
