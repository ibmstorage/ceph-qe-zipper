"""Dev builds need a location. Release builds need a file name. CLI overrides win."""

from __future__ import annotations

from pathlib import Path

import pytest

from framework.context.errors import ContextError
from framework.context.loader import ROOT, load_env_context

HA = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces.yaml"


def test_release_profile_pins_the_developer_package() -> None:
    env = load_env_context(HA, env_name="unit")
    package = env.clusters["scale-1"].installer
    assert package.build == "release"
    assert package.edition == "developer"
    assert package.version == "6.0.2"
    assert package.filename.startswith("Storage_Scale_Developer-")


def test_dev_profile_requires_a_location() -> None:
    with pytest.raises(ContextError, match="dev build requires"):
        load_env_context(HA, env_name="unit", scale_profile="scale-6.0-dev")


def test_cli_export_selects_a_dev_build() -> None:
    env = load_env_context(
        HA,
        env_name="unit",
        scale_profile="scale-6.0-dev",
        installer_export="nfs.lab.example:/export/scale-dev",
        installer_filename="Storage_Scale_Developer-6.0.2.0-dev.install",
    )
    package = env.clusters["scale-1"].installer
    assert package.build == "dev"
    assert package.location == "nfs.lab.example:/export/scale-dev"
    assert package.filename.endswith("-dev.install")


def test_credentials_supply_the_dev_location(tmp_path: Path) -> None:
    creds = tmp_path / "credentials.yaml"
    creds.write_text(
        "scale_installer:\n  nfs_server: nfs.lab.example:/export/nightly\n",
        encoding="utf-8",
    )
    env = load_env_context(
        HA,
        env_name="unit",
        scale_profile="scale-6.0-dev",
        credentials=creds,
    )
    assert env.clusters["scale-1"].installer.location == "nfs.lab.example:/export/nightly"


def test_local_file_path_selects_that_installer(tmp_path: Path) -> None:
    installer = tmp_path / "Storage_Scale_Advanced-6.0.1.2-x86_64-Linux-install"
    installer.write_text("stub", encoding="utf-8")
    env = load_env_context(HA, env_name="unit", installer_export=str(installer))
    package = env.clusters["scale-1"].installer
    assert package.source == "local"
    assert package.location == str(installer)
    assert package.filename == installer.name


def test_local_folder_with_one_installer(tmp_path: Path) -> None:
    folder = tmp_path / "installers"
    folder.mkdir()
    installer = folder / "Storage_Scale_Advanced-6.0.1.2-x86_64-Linux-install"
    installer.write_text("stub", encoding="utf-8")
    env = load_env_context(
        HA,
        env_name="unit",
        installer_export=str(folder),
        installer_source="local",
    )
    package = env.clusters["scale-1"].installer
    assert package.source == "local"
    assert package.location == str(folder)
    assert package.filename == installer.name


def test_local_folder_with_several_installers_needs_a_filename(tmp_path: Path) -> None:
    folder = tmp_path / "installers"
    folder.mkdir()
    for name in (
        "Storage_Scale_Advanced-6.0.1.2-x86_64-Linux-install",
        "Storage_Scale_Developer-6.0.2.0-x86_64-Linux-install",
    ):
        (folder / name).write_text("stub", encoding="utf-8")
    with pytest.raises(ContextError, match="multiple installers"):
        load_env_context(HA, env_name="unit", installer_export=str(folder))


def test_local_folder_honors_an_explicit_filename(tmp_path: Path) -> None:
    folder = tmp_path / "installers"
    folder.mkdir()
    chosen = "Storage_Scale_Advanced-6.0.1.2-x86_64-Linux-install"
    for name in (chosen, "Storage_Scale_Developer-6.0.2.0-x86_64-Linux-install"):
        (folder / name).write_text("stub", encoding="utf-8")
    env = load_env_context(
        HA,
        env_name="unit",
        installer_export=str(folder),
        installer_filename=chosen,
    )
    assert env.clusters["scale-1"].installer.filename == chosen
