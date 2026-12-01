"""CLI help and dry-run deploy/teardown."""

from __future__ import annotations

from pathlib import Path

from cli.main import main
from framework.context.loader import ROOT
from tests.unit.support import write_test_credentials

HA = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces.yaml"


def test_help_exits_zero() -> None:
    try:
        code = main(["--help"])
    except SystemExit as exc:
        code = int(exc.code or 0)
    assert code == 0


def test_deploy_dry_run_writes_manifest(tmp_path: Path) -> None:
    creds = write_test_credentials(tmp_path)
    code = main(
        [
            "deploy",
            "--context",
            str(HA),
            "--env-name",
            "unit",
            "--work-dir",
            str(tmp_path),
            "--credentials",
            str(creds),
            "--dry-run",
            "--installer-export",
            "nfs.lab.example:/export/scale",
        ]
    )
    assert code == 0
    assert (tmp_path / "context" / "unit" / "run.yaml").is_file()


def test_deploy_requires_context() -> None:
    assert main(["deploy", "--env-name", "unit", "--dry-run"]) == 2


def test_teardown_rejects_unknown_level() -> None:
    try:
        code = main(["teardown", "--env-name", "unit", "--level", "odf"])
    except SystemExit as exc:
        code = int(exc.code or 2)
    assert code == 2


def test_teardown_dry_run_all() -> None:
    assert main(["teardown", "--env-name", "unit", "--level", "all", "--dry-run"]) == 0


def test_deploy_rejects_dev_profile_without_a_location() -> None:
    code = main(
        [
            "deploy",
            "--context",
            str(HA),
            "--env-name",
            "unit",
            "--scale-profile",
            "scale-6.0-dev",
            "--dry-run",
        ]
    )
    assert code == 2


def test_deploy_dry_run_uploads_a_local_installer(tmp_path: Path) -> None:
    installer = tmp_path / "Storage_Scale_Advanced-6.0.1.2-x86_64-Linux-install"
    installer.write_text("stub", encoding="utf-8")
    work = tmp_path / "work"
    creds = write_test_credentials(tmp_path)
    code = main(
        [
            "deploy",
            "--context",
            str(HA),
            "--env-name",
            "unit-local",
            "--work-dir",
            str(work),
            "--credentials",
            str(creds),
            "--dry-run",
            "--installer-source",
            "local",
            "--installer-export",
            str(installer),
        ]
    )
    assert code == 0
    assert (work / "context" / "unit-local" / "run.yaml").is_file()


def test_deploy_parses_repeated_ssh_public_key(tmp_path: Path) -> None:
    from cli.args import parse_args

    pub_a = tmp_path / "a.pub"
    pub_b = tmp_path / "b.pub"
    pub_a.write_text("ssh-ed25519 A a\n", encoding="utf-8")
    pub_b.write_text("ssh-ed25519 B b\n", encoding="utf-8")
    args = parse_args(
        [
            "deploy",
            "--context",
            str(HA),
            "--env-name",
            "unit",
            "--ssh-public-key",
            str(pub_a),
            "--ssh-public-key",
            str(pub_b),
            "--dry-run",
            "--installer-export",
            "nfs.lab.example:/export/scale",
        ]
    )
    assert args.ssh_public_keys == [str(pub_a), str(pub_b)]


def test_parse_ocpvirt_namespace() -> None:
    from cli.args import parse_args

    deploy = parse_args(
        [
            "deploy",
            "--context",
            "deployments/infra/scale/scale-ocpvirt-ces.yaml",
            "--env-name",
            "unit",
            "--ocpvirt-namespace",
            "lab-profile-a",
            "--dry-run",
            "--installer-export",
            "nfs.lab.example:/export/scale",
        ]
    )
    assert deploy.ocpvirt_namespace == "lab-profile-a"
    teardown = parse_args(
        [
            "teardown",
            "--env-name",
            "unit",
            "--ocpvirt-namespace",
            "lab-profile-b",
            "--level",
            "all",
        ]
    )
    assert teardown.ocpvirt_namespace == "lab-profile-b"


def test_deploy_accepts_a_dev_build_location(tmp_path: Path) -> None:
    creds = write_test_credentials(tmp_path)
    code = main(
        [
            "deploy",
            "--context",
            str(HA),
            "--env-name",
            "unit-dev",
            "--work-dir",
            str(tmp_path),
            "--credentials",
            str(creds),
            "--dry-run",
            "--scale-profile",
            "scale-6.0-dev",
            "--installer-export",
            "nfs.lab.example:/export/scale-dev",
        ]
    )
    assert code == 0
