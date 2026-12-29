"""ZGW (RGW NSFS) script render + dry-run bring-up on protocol nodes."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from cli.main import main
from framework.context.errors import ContextError
from framework.context.loader import ROOT, load_env_context
from helpers.ssh import RecordingRunner
from library.zgw.config import ZgwBringupSpec, load_zgw_profile
from library.zgw.script import render_bringup_script
from workflows.zgw.bringup import (
    bringup_zgw_on_protocol_node,
    pick_zgw_protocol_node,
    resolve_gpfs_root,
)


def test_render_script_has_source_build_steps() -> None:
    script = render_bringup_script(
        ZgwBringupSpec(),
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
    assert "nproc" in script
    assert "sport = :$PORT" in script
    assert "ERROR: TCP port" in script
    assert "WITH_MGR=OFF" in script
    assert "nsfs-impersonate-fixture.py" in script
    assert "zgw-testid" in script
    assert "ssl_port=" in script
    assert "zgw-lab.crt" in script
    assert "SSL_PORT=8443" in script


def test_load_zgw_profile_from_shipped_config() -> None:
    spec = load_zgw_profile(ROOT / "configs/configuration.yaml", profile="zgw-default")
    assert spec.branch == "rgw-standalone"
    assert "ceph/ceph" in spec.repo_url
    assert spec.port == 8000
    assert spec.ssl_port == 8443
    assert spec.ninja_jobs == 0


def test_deploy_dry_run_without_services_zgw_skips_install(tmp_path: Path) -> None:
    from tests.unit.support import write_test_credentials

    ha = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces.yaml"
    creds = write_test_credentials(tmp_path)
    code = main(
        [
            "deploy",
            "--context",
            str(ha),
            "--env-name",
            "zgw-skip",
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
    manifest = tmp_path / "context" / "zgw-skip" / "run.yaml"
    loaded = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    assert "zgw" not in loaded


def test_deploy_dry_run_with_services_zgw_on_protocol(tmp_path: Path) -> None:
    from tests.unit.support import write_test_credentials

    ctx = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces-s3-zgw.yaml"
    creds = write_test_credentials(tmp_path)
    code = main(
        [
            "deploy",
            "--context",
            str(ctx),
            "--env-name",
            "zgw-deploy",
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
    manifest = tmp_path / "context" / "zgw-deploy" / "run.yaml"
    loaded = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    assert loaded["zgw"]["placement"] == "protocol"
    assert loaded["zgw"]["port"] == 8000
    assert loaded["zgw"]["endpoint"].startswith("http://")
    assert loaded["zgw"]["account_name"] == "testid"
    assert loaded["zgw"]["bucket_name"] == "zgw-testid"
    assert loaded["zgw"]["access_key"]
    assert loaded["zgw"]["https_endpoint"].startswith("https://")
    p1 = next(n for n in loaded["nodes"] if n["id"] == "p1")
    assert "zgw" in p1["roles"]
    assert "protocol" in p1["roles"]


def test_zgw_context_loads(tmp_path: Path) -> None:
    from tests.unit.support import write_test_credentials

    creds = write_test_credentials(tmp_path)
    env = load_env_context(
        ROOT / "deployments/infra/scale/scale-ibm-vpc-ces-s3-zgw.yaml",
        env_name="zgw-ctx",
        credentials=creds,
    )
    spec = next(iter(env.clusters.values()))
    assert spec.zgw is not None
    assert spec.zgw.profile == "zgw-default"
    assert len(spec.zgw_nodes()) == 1
    assert spec.zgw_nodes()[0].id == "p1"


def test_pick_zgw_protocol_node_and_root() -> None:
    node = pick_zgw_protocol_node(
        {
            "nodes": [
                {
                    "id": "n1",
                    "name": "env-n1",
                    "private_ip": "10.0.0.5",
                    "roles": ["quorum", "manager", "nsd"],
                },
                {
                    "id": "p1",
                    "name": "env-p1",
                    "private_ip": "10.0.0.20",
                    "roles": ["protocol", "zgw"],
                },
            ],
            "filesystem_mount": "/ibm/scale_volume",
        }
    )
    assert node["private_ip"] == "10.0.0.20"
    assert resolve_gpfs_root(ZgwBringupSpec(), "/ibm/scale_volume") == (
        "/ibm/scale_volume/rgw-nsfs"
    )


def test_bringup_dry_run_updates_manifest(tmp_path: Path) -> None:
    env = "zgw-unit"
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
                        "id": "p1",
                        "name": "env-p1",
                        "private_ip": "192.0.2.20",
                        "roles": ["protocol", "zgw"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    info = bringup_zgw_on_protocol_node(
        env_name=env,
        work_dir=work,
        runner=RecordingRunner(),
        configuration=ROOT / "configs/configuration.yaml",
        dry_run=True,
    )
    assert info["host"] == "192.0.2.20"
    assert info["placement"] == "protocol"
    assert info["endpoint"] == "http://192.0.2.20:8000/"
    assert info["https_endpoint"] == "https://192.0.2.20:8443/"
    assert info["ssl_port"] == 8443
    assert info["build_dir"] == "/root/ceph-nsfs/build"
    loaded = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    assert loaded["zgw"]["host"] == "192.0.2.20"
    assert loaded["zgw"]["https_endpoint"] == "https://192.0.2.20:8443/"


def test_services_zgw_without_role_raises(tmp_path: Path) -> None:
    from tests.unit.support import write_test_credentials

    creds = write_test_credentials(tmp_path)
    bad = tmp_path / "bad.yaml"
    bad.write_text(
        """
context:
  clusters:
    scale-1:
      platform: scale
      infra: ibm_cloud
      infra_profile: qe_eu_scale
      os_profile: rhel9-default
      scale_profile: scale-6.0-toolkit
      nodes:
        - id: n1
          instance_profile: bx2-8x32
          roles: [quorum, manager, nsd, protocol, admin]
          failure_group: 1
          data_volumes: { count: 1, capacity_gb: 100 }
      filesystem:
        name: scale_volume
        mount: /ibm/scale_volume
        nsd_access: local
        data_replicas: 1
        metadata_replicas: 1
      services:
        ces:
          profile: ces-default
          protocols: [nfs]
          address_count: 1
        zgw:
          profile: zgw-default
""",
        encoding="utf-8",
    )
    with pytest.raises(ContextError, match="role 'zgw'"):
        load_env_context(bad, env_name="bad-zgw", credentials=creds)
