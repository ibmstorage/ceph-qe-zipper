"""run-tests plugin loads the deploy manifest into runtime context."""

from __future__ import annotations

from pathlib import Path

import yaml

from framework.context.run_manifest import env_work_root, load_run_manifest
from framework.fixtures.env import set_runtime_context
from tests.zypper_plugin import pytest_configure


class _FakeConfig:
    def __init__(self, options: dict[str, str]) -> None:
        self._options = options

    def getoption(self, name: str) -> str:
        return self._options.get(name, "")


def test_load_run_manifest_round_trip(tmp_path: Path) -> None:
    env_name = "fixture-env"
    root = env_work_root(tmp_path, env_name)
    root.mkdir(parents=True)
    payload = {
        "env_name": env_name,
        "ces_addresses": ["10.0.0.10", "10.0.0.11"],
        "protocols": ["nfs", "smb"],
        "filesystem_mount": "/ibm/scale_volume",
        "clients": [{"id": "c1", "private_ip": "10.0.0.50", "access": "protocol"}],
        "scale_clients": [{"id": "g1", "private_ip": "10.0.0.51", "access": "gpfs"}],
        "nodes": [{"id": "n4", "private_ip": "10.0.0.14"}],
    }
    path = root / "run.yaml"
    path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    loaded = load_run_manifest(path)
    assert loaded["ces_addresses"] == ["10.0.0.10", "10.0.0.11"]
    assert loaded["protocols"] == ["nfs", "smb"]
    assert loaded["scale_clients"][0]["access"] == "gpfs"


def test_pytest_configure_injects_manifest(tmp_path: Path) -> None:
    env_name = "plugin-env"
    root = env_work_root(tmp_path, env_name)
    root.mkdir(parents=True)
    (root / "run.yaml").write_text(
        yaml.safe_dump(
            {
                "env_name": env_name,
                "ces_addresses": ["192.0.2.10"],
                "protocols": ["nfs"],
                "filesystem_mount": "/ibm/scale_volume",
            }
        ),
        encoding="utf-8",
    )
    set_runtime_context(None)
    pytest_configure(
        _FakeConfig(  # type: ignore[arg-type]
            {
                "--zypper-env-name": env_name,
                "--zypper-work-dir": str(tmp_path),
                "--zypper-context": "",
                "--zypper-credentials": "",
                "--zypper-configuration": "",
            }
        )
    )
    from framework.fixtures.env import get_runtime_context

    ctx = get_runtime_context()
    assert ctx is not None
    assert ctx["run_manifest"]["protocols"] == ["nfs"]
    assert ctx["run_manifest"]["ces_addresses"] == ["192.0.2.10"]
