"""MmS3 argv locks and key parsing."""

from __future__ import annotations

import pytest

from helpers.ssh import RecordingRunner
from library.scale.exceptions import UnsupportedScaleCommand
from library.scale.mms3 import MmS3, parse_mms3_access_secret, raise_if_mms3_failed


def test_raise_if_mms3_failed_on_soft_create() -> None:
    out = (
        "Failed to create account zyp-acc-x.\n"
        "Reason: Failed to create account directory at path /ibm/fs/s3-acc/x.,\n"
        " Error: exit status 1\n"
    )
    with pytest.raises(RuntimeError, match="Failed to create account"):
        raise_if_mms3_failed(out, ["/usr/lpp/mmfs/bin/mms3", "account", "create", "zyp-acc-x"])


def test_raise_if_mms3_failed_skips_list_missing() -> None:
    out = "Failed to list account zyp-missing. Error: Account does not exist\n"
    # list is not mutating — callers interpret missing accounts.
    raise_if_mms3_failed(out, ["/usr/lpp/mmfs/bin/mms3", "account", "list", "zyp-missing"])


def test_mms3_account_create_raises_on_soft_fail() -> None:
    class SoftFailRunner(RecordingRunner):
        def run(self, host: str, argv: list[str], *, secret: bool = False, action: str = "") -> str:
            super().run(host, argv, secret=secret, action=action)
            if argv[1:3] == ["account", "create"]:
                return (
                    "Failed to create account zyp-acc-x.\n"
                    "Reason: Failed to create account directory at path /p.,\n"
                )
            return ""

    s3 = MmS3(SoftFailRunner(), "h", binary="/usr/lpp/mmfs/bin/mms3")
    with pytest.raises(RuntimeError, match="Failed to create account"):
        s3.account_create("zyp-acc-x", uid=1, gid=1, new_buckets_path="/p")


def test_parse_mms3_access_secret() -> None:
    text = (
        "Account zypper-s3 created successfully\n"
        "Access Key             Secret Key\n"
        "AbCdEfGhIjKlMnOpQrSt    ZyXwVuTsRqPoNmLkJiHgFeDcBa0987654321AbCd\n"
    )
    keys = parse_mms3_access_secret(text, account_name="zypper-s3")
    assert keys.access_key == "AbCdEfGhIjKlMnOpQrSt"
    assert keys.secret_key.startswith("ZyXwVuTs")


def test_mms3_account_and_bucket_argv() -> None:
    runner = RecordingRunner()
    s3 = MmS3(runner, "h", binary="/usr/lpp/mmfs/bin/mms3")
    s3.config_list()
    s3.config_change("ALLOW_HTTP=true")
    s3.account_create(
        "zypper-s3",
        uid=9101,
        gid=9101,
        new_buckets_path="/ibm/scale_volume/s3",
    )
    s3.account_list("zypper-s3")
    s3.account_update("zypper-s3", access_key="NEWACCESSKEY000001", secret_key="newsecret")
    s3.bucket_create(
        "zypper-test",
        account_name="zypper-s3",
        filesystem_path="/ibm/scale_volume/s3/zypper-test",
    )
    s3.bucket_list()
    s3.bucket_update("zypper-test", filesystem_path="/ibm/scale_volume/s3/zypper-test2", force=True)
    s3.bucket_delete("zypper-test")
    s3.account_delete("zypper-s3")
    assert runner.calls[0][1] == ["/usr/lpp/mmfs/bin/mms3", "config", "list"]
    assert runner.calls[1][1] == [
        "/usr/lpp/mmfs/bin/mms3",
        "config",
        "change",
        "ALLOW_HTTP=true",
        "--force",
    ]
    assert runner.calls[2][1] == [
        "/usr/lpp/mmfs/bin/mms3",
        "account",
        "create",
        "zypper-s3",
        "--uid",
        "9101",
        "--gid",
        "9101",
        "--newBucketsPath",
        "/ibm/scale_volume/s3",
    ]
    assert runner.calls[4][1][:4] == [
        "/usr/lpp/mmfs/bin/mms3",
        "account",
        "update",
        "zypper-s3",
    ]
    with pytest.raises(UnsupportedScaleCommand):
        MmS3(runner, "h").account_create("")
    with pytest.raises(UnsupportedScaleCommand):
        s3.bucket_create("b", account_name="a", filesystem_path="relative")
    with pytest.raises(UnsupportedScaleCommand):
        s3.account_update("zypper-s3")
