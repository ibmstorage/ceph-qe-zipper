"""Local operator SSH public keys on provisioned hosts."""

from __future__ import annotations

from pathlib import Path

import pytest

from framework.context.loader import ROOT, load_env_context
from framework.platforms.scale.deployer import deploy_environment
from helpers.authorized_keys import (
    inject_authorized_keys,
    load_public_key_lines,
    precheck_public_keys,
    resolve_public_key_paths,
)
from helpers.ssh import RecordingRunner
from library.ibmcloud.fake import FakeCloudProvider
from tests.unit.support import write_test_credentials

HA = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces.yaml"


def test_resolve_includes_configured_and_private_key_sibling(tmp_path: Path) -> None:
    private = tmp_path / "lab_key"
    private.write_text("private", encoding="utf-8")
    sibling = tmp_path / "lab_key.pub"
    sibling.write_text("ssh-ed25519 AAAASIB lab@host\n", encoding="utf-8")
    extra = tmp_path / "sunnagar.pub"
    extra.write_text("ecdsa-sha2-nistp521 AAAATEST operator@laptop\n", encoding="utf-8")

    paths = resolve_public_key_paths(
        configured=[str(extra)],
        private_key=str(private),
    )
    assert paths == [extra.resolve(), sibling.resolve()]
    lines = load_public_key_lines(paths)
    assert lines == [
        "ecdsa-sha2-nistp521 AAAATEST operator@laptop",
        "ssh-ed25519 AAAASIB lab@host",
    ]


def test_missing_configured_public_key_raises(tmp_path: Path) -> None:
    missing = tmp_path / "missing.pub"
    with pytest.raises(FileNotFoundError, match="SSH public key not found"):
        resolve_public_key_paths(configured=[str(missing)])


def test_precheck_rejects_empty_public_key_file(tmp_path: Path) -> None:
    empty = tmp_path / "empty.pub"
    empty.write_text("# comment only\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no usable key lines"):
        precheck_public_keys(configured=[str(empty)])


def test_deploy_fails_before_provision_when_public_key_missing(tmp_path: Path) -> None:
    missing = tmp_path / "missing.pub"
    env = load_env_context(
        HA,
        env_name="ssh-missing",
        credentials=write_test_credentials(tmp_path),
        installer_export="nfs.lab.example:/export/scale",
    )
    cloud = FakeCloudProvider()
    runner = RecordingRunner()
    with pytest.raises(FileNotFoundError, match="before deploy"):
        deploy_environment(
            env,
            work_dir=tmp_path,
            provider=cloud,
            runner=runner,
            dry_run=True,
            ssh_public_keys=[str(missing)],
        )
    assert cloud.instances == {}
    assert runner.calls == []
    assert runner.uploads == []


def test_inject_authorized_keys_uploads_and_appends() -> None:
    runner = RecordingRunner()
    inject_authorized_keys(["10.0.0.1", "10.0.0.2"], ["ssh-ed25519 AAAATEST me@here"], runner)
    assert runner.uploads
    assert all(host in {"10.0.0.1", "10.0.0.2"} for host, _local, _remote in runner.uploads)
    assert any("authorized_keys" in " ".join(argv) for _host, argv in runner.calls)


def test_deploy_installs_local_public_keys_on_all_hosts(tmp_path: Path) -> None:
    pub = tmp_path / "sunnagar.pub"
    pub.write_text("ecdsa-sha2-nistp521 AAAATEST operator@laptop\n", encoding="utf-8")
    env = load_env_context(
        HA,
        env_name="ssh-keys",
        credentials=write_test_credentials(tmp_path),
        installer_export="nfs.lab.example:/export/scale",
    )
    cloud = FakeCloudProvider()
    runner = RecordingRunner()
    deploy_environment(
        env,
        work_dir=tmp_path,
        provider=cloud,
        runner=runner,
        dry_run=True,
        ssh_public_keys=[str(pub)],
    )
    expected = {node.private_ip for node in cloud.instances.values()}
    uploaded_hosts = {host for host, _local, _remote in runner.uploads}
    assert expected <= uploaded_hosts
    assert len(expected) == 6  # 4 scale + protocol client + gpfs client
