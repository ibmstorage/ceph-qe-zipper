"""CLI options for ceph-zypper run-tests. Deploy and teardown stay outside pytest."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from framework.context.loader import ROOT
from framework.context.run_manifest import env_work_root, load_run_manifest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--zypper-env-name", action="store", default="")
    parser.addoption("--zypper-context", action="store", default="")
    parser.addoption("--zypper-work-dir", action="store", default="")
    parser.addoption("--zypper-credentials", action="store", default="")
    parser.addoption("--zypper-configuration", action="store", default="")


def pytest_configure(config: pytest.Config) -> None:
    from framework.fixtures.env import set_runtime_context

    env_name = str(config.getoption("--zypper-env-name") or "")
    context = str(config.getoption("--zypper-context") or "")
    work_dir = str(config.getoption("--zypper-work-dir") or "")
    credentials = str(config.getoption("--zypper-credentials") or "")
    configuration = str(config.getoption("--zypper-configuration") or "")
    if not env_name:
        set_runtime_context(None)
        return

    work = Path(work_dir) if work_dir else ROOT / "work"
    manifest_path = env_work_root(work, env_name) / "run.yaml"
    manifest: dict[str, Any] = {}
    if manifest_path.is_file():
        manifest = load_run_manifest(manifest_path)

    runtime: dict[str, Any] = {
        "env_name": env_name,
        "context": context,
        "work_dir": str(work),
        "credentials": credentials,
        "configuration": configuration,
        "run_manifest_path": str(manifest_path),
        "run_manifest": manifest,
    }
    set_runtime_context(runtime)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip protocol-marked tests when that protocol is not in the run manifest."""
    from framework.fixtures.env import get_runtime_context

    ctx = get_runtime_context()
    if not ctx:
        return
    manifest = ctx.get("run_manifest")
    if not isinstance(manifest, dict) or not manifest:
        return
    configured = {str(item) for item in (manifest.get("protocols") or ())}
    if not configured:
        return
    for item in items:
        for protocol in ("nfs", "smb", "s3"):
            if item.get_closest_marker(protocol) and protocol not in configured:
                item.add_marker(
                    pytest.mark.skip(reason=f"{protocol} not in run manifest protocols")
                )
