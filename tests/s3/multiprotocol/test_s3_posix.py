"""S3 ↔ POSIX (GPFS client) unified namespace checks."""

from __future__ import annotations

import shlex

import pytest

from framework.fixtures.s3_io import delete_object, get_object_bytes, put_object_bytes, sha256_bytes

pytestmark = [
    pytest.mark.multiprotocol,
    pytest.mark.ces,
    pytest.mark.s3,
    pytest.mark.gpfs,
    pytest.mark.scale,
]


def test_s3_401_s3_to_posix(
    s3_client,
    s3_bucket_name: str,
    s3_bucket_fs_path: str,
    s3_object_key: str,
    gpfs_client_private_ip: str,
    ssh_runner,
) -> None:
    body = b"s3-to-posix-payload"
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)
    remote = f"{s3_bucket_fs_path.rstrip('/')}/{s3_object_key}"
    # NSFS may nest keys; try direct path then find under bucket root.
    try:
        out = ssh_runner.run(
            gpfs_client_private_ip,
            ["bash", "-lc", f"test -f {shlex.quote(remote)} && sha256sum {shlex.quote(remote)}"],
        )
        assert sha256_bytes(body) in out
    except RuntimeError:
        found = ssh_runner.run(
            gpfs_client_private_ip,
            [
                "bash",
                "-lc",
                (
                    f"f=$(find {shlex.quote(s3_bucket_fs_path)} -type f -name "
                    f"{shlex.quote(s3_object_key.split('/')[-1])} | head -1); "
                    f'test -n "$f" && sha256sum "$f"'
                ),
            ],
        )
        assert sha256_bytes(body) in found
    finally:
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_s3_411_posix_to_s3(
    s3_client,
    s3_bucket_name: str,
    s3_bucket_fs_path: str,
    s3_object_key: str,
    gpfs_client_private_ip: str,
    ssh_runner,
) -> None:
    body = b"posix-to-s3-payload"
    # Place file where NSFS expects objects for this bucket (flat key under bucket dir).
    key = s3_object_key.split("/")[-1]
    remote = f"{s3_bucket_fs_path.rstrip('/')}/{key}"
    ssh_runner.run(
        gpfs_client_private_ip,
        [
            "bash",
            "-lc",
            (
                f"printf '%s' {shlex.quote(body.decode())} > {shlex.quote(remote)} && "
                f"sync && test -s {shlex.quote(remote)}"
            ),
        ],
    )
    try:
        got = get_object_bytes(s3_client, s3_bucket_name, key)
        assert got == body
    finally:
        try:
            delete_object(s3_client, s3_bucket_name, key)
        except Exception:  # noqa: BLE001
            pass
        try:
            ssh_runner.run(gpfs_client_private_ip, ["rm", "-f", remote])
        except RuntimeError:
            pass
