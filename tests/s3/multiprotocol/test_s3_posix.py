"""S3 ↔ POSIX (GPFS client) unified namespace checks.

Markers: ``multiprotocol``, ``gpfs``, ``ces``, ``s3``, ``scale``.
TC range: S3-TC-140 … S3-TC-141 — see ``docs/s3-test-cases.md``.
"""

from __future__ import annotations

import shlex

import pytest

from framework.fixtures.s3_io import delete_object, get_object_bytes, put_object_bytes, sha256_bytes
from tests.s3._support import step

pytestmark = [
    pytest.mark.multiprotocol,
    pytest.mark.ces,
    pytest.mark.s3,
    pytest.mark.gpfs,
    pytest.mark.scale,
]


def test_s3_to_posix(
    s3_client,
    s3_bucket_name: str,
    s3_bucket_fs_path: str,
    s3_object_key: str,
    gpfs_client_private_ip: str,
    ssh_runner,
) -> None:
    """S3-TC-140: S3 PUT visible as POSIX file on GPFS client.

    Objective: Object written via S3 appears under the bucket filesystem path.
    Prerequisites: Common live S3; GPFS client VSI; ``s3_bucket_fs_path`` mounted.
    Validates: Remote sha256sum contains sha256 of PUT body (direct path or find).
    Acceptance: Digest match; S3 object deleted in finally.
    """
    body = b"s3-to-posix-payload"
    step("Put object via S3")
    put_object_bytes(s3_client, s3_bucket_name, s3_object_key, body)
    remote = f"{s3_bucket_fs_path.rstrip('/')}/{s3_object_key}"
    # NSFS may nest keys; try direct path then find under bucket root.
    try:
        step("Confirm POSIX sha256sum matches put body")
        out = ssh_runner.run(
            gpfs_client_private_ip,
            ["bash", "-lc", f"test -f {shlex.quote(remote)} && sha256sum {shlex.quote(remote)}"],
        )
        assert sha256_bytes(body) in out
    except RuntimeError:
        step("Direct path missing; find file and confirm sha256sum")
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
        step("Cleanup: delete S3 object")
        delete_object(s3_client, s3_bucket_name, s3_object_key)


def test_posix_to_s3(
    s3_client,
    s3_bucket_name: str,
    s3_bucket_fs_path: str,
    s3_object_key: str,
    gpfs_client_private_ip: str,
    ssh_runner,
) -> None:
    """S3-TC-141: POSIX write under bucket path readable via S3 GET.

    Objective: File created on GPFS under the bucket dir is readable as an S3 object.
    Prerequisites: Common live S3; GPFS client; writable ``s3_bucket_fs_path``.
    Validates: S3 GET == POSIX-written body.
    Acceptance: Content match; object and remote file removed in finally.
    """
    body = b"posix-to-s3-payload"
    # Place file where NSFS expects objects for this bucket (flat key under bucket dir).
    key = s3_object_key.split("/")[-1]
    remote = f"{s3_bucket_fs_path.rstrip('/')}/{key}"
    step("Write file on GPFS under bucket path")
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
        step("Confirm S3 GET matches POSIX body")
        got = get_object_bytes(s3_client, s3_bucket_name, key)
        assert got == body
    finally:
        step("Cleanup: delete S3 object and remote file")
        try:
            delete_object(s3_client, s3_bucket_name, key)
        except Exception:  # noqa: BLE001
            pass
        try:
            ssh_runner.run(gpfs_client_private_ip, ["rm", "-f", remote])
        except RuntimeError:
            pass
