"""Zipper (RGW NSFS) script render + dry-run bring-up on GPFS clients."""

from __future__ import annotations

from pathlib import Path

import yaml

from cli.main import main
from framework.context.loader import ROOT
from helpers.ssh import RecordingRunner
from library.zipper.config import ZipperBringupSpec, load_zipper_profile
from library.zipper.script import render_bringup_script
from workflows.zipper.bringup import (
    bringup_zipper_on_gpfs_client,
    pick_gpfs_client,
    resolve_gpfs_root,
)


def test_render_script_has_source_build_steps() -> None:
    script = render_bringup_script(
        ZipperBringupSpec(),
        gpfs_root="/ibm/scale_volume/rgw-nsfs",
    )
    assert "git clone" in script
    assert "dnf install" in script
    assert "install-deps.sh" in script
    assert "./do_cmake.sh" in script
    assert "ninja" in script and "bin/radosgw" in script
    assert "rgw-vstart.sh" in script
    assert "rgw_nsfs_impersonate" in script
    assert "rpmbuild" not in script
    assert "/ibm/scale_volume/rgw-nsfs" in script


def test_load_zipper_profile_from_shipped_config() -> None:
    spec = load_zipper_profile(ROOT / "configs/configuration.yaml")
    assert spec.enabled is True
    assert spec.branch == "rgw-standalone"
    assert "ceph/ceph" in spec.repo_url
    assert spec.port == 8000


def test_deploy_dry_run_installs_zipper_on_gpfs_client(tmp_path: Path) -> None:
    """Deploy writes zipper: on first GPFS client when access=gpfs exists."""
    from tests.unit.support import write_test_credentials

    ha = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces.yaml"

    creds = write_test_credentials(tmp_path)
    code = main(
        [
            "deploy",
            "--context",
            str(ha),
            "--env-name",
            "zipper-deploy",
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
    manifest = tmp_path / "context" / "zipper-deploy" / "run.yaml"
    loaded = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    gpfs = loaded.get("scale_clients") or []
    assert gpfs
    assert loaded["zipper"]["placement"] == "gpfs-client"
    assert loaded["zipper"]["port"] == 8000
    assert loaded["zipper"]["host"] == gpfs[0]["private_ip"]


def test_pick_gpfs_client_and_root() -> None:
    node = pick_gpfs_client(
        {
            "nodes": [
                {
                    "name": "n1",
                    "private_ip": "10.0.0.5",
                    "roles": ["quorum", "manager", "nsd", "protocol"],
                },
            ],
            "scale_clients": [
                {
                    "name": "gpfs-client-1-0",
                    "private_ip": "10.0.0.50",
                    "access": "gpfs",
                }
            ],
            "filesystem_mount": "/ibm/scale_volume",
        }
    )
    assert node["private_ip"] == "10.0.0.50"
    assert resolve_gpfs_root(ZipperBringupSpec(), "/ibm/scale_volume") == (
        "/ibm/scale_volume/rgw-nsfs"
    )


def test_bringup_dry_run_updates_manifest(tmp_path: Path) -> None:
    env = "zipper-unit"
    work = tmp_path / "work"
    manifest = work / "context" / env / "run.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        yaml.safe_dump(
            {
                "env_name": env,
                "filesystem_mount": "/ibm/scale_volume",
                "nodes": [
                    {
                        "id": "n1",
                        "name": "env-n1",
                        "private_ip": "192.0.2.10",
                        "roles": ["quorum", "manager", "nsd", "protocol"],
                    }
                ],
                "scale_clients": [
                    {
                        "id": "gpfs-client-1-0",
                        "name": "env-gpfs-client",
                        "private_ip": "192.0.2.50",
                        "access": "gpfs",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    info = bringup_zipper_on_gpfs_client(
        env_name=env,
        work_dir=work,
        runner=RecordingRunner(),
        configuration=ROOT / "configs/configuration.yaml",
        dry_run=True,
    )
    assert info["host"] == "192.0.2.50"
    assert info["placement"] == "gpfs-client"
    assert info["endpoint"] == "http://192.0.2.50:8000/"
    loaded = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    assert loaded["zipper"]["host"] == "192.0.2.50"


def test_brownfield_zipper_bringup_from_test_case(tmp_path: Path) -> None:
    """Brownfield / upgrade test cases can bring up zipper on an existing cluster."""
    env = "zipper-brownfield"
    work = tmp_path / "work"
    manifest = work / "context" / env / "run.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        yaml.safe_dump(
            {
                "env_name": env,
                "filesystem_mount": "/ibm/scale_volume",
                "scale_clients": [
                    {
                        "name": "gpfs-client",
                        "private_ip": "192.0.2.60",
                        "access": "gpfs",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    info = bringup_zipper_on_gpfs_client(
        env_name=env,
        work_dir=work,
        runner=RecordingRunner(),
        configuration=ROOT / "configs/configuration.yaml",
        dry_run=True,
    )
    assert info["endpoint"] == "http://192.0.2.60:8000/"
    assert info["placement"] == "gpfs-client"
    loaded = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    assert loaded["zipper"]["endpoint"] == "http://192.0.2.60:8000/"
    assert loaded["zipper"]["host"] == "192.0.2.60"
