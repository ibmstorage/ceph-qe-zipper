"""CLI options for ceph-zypper run-tests. Deploy and teardown stay outside pytest."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

import pytest

from framework.context.loader import ROOT
from framework.context.run_manifest import env_work_root, load_run_manifest

_TEST_LOG = logging.getLogger("ceph-zypper.tests")
_OUTCOME_ATTR = "_zypper_call_outcome"


def _banner_newline() -> None:
    """Separate pytest ``-v`` nodeid from the next log line when ``-s`` is on.

    Must be a raw write *before* the formatted log record — a ``\\n`` inside
    the message still leaves ``nodeid TIMESTAMP | INFO | … |`` on one line.
    """
    sys.stderr.write("\n")
    sys.stderr.flush()


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--zypper-env-name", action="store", default="")
    parser.addoption("--zypper-context", action="store", default="")
    parser.addoption("--zypper-work-dir", action="store", default="")
    parser.addoption("--zypper-credentials", action="store", default="")
    parser.addoption("--zypper-configuration", action="store", default="")
    parser.addoption(
        "--ssh-log",
        action="store",
        default=None,
        help="SSH console style: summary|full (default: CLI/env / summary).",
    )


def pytest_configure(config: pytest.Config) -> None:
    from framework.fixtures.env import set_runtime_context

    ssh_log_opt = config.getoption("--ssh-log")
    if ssh_log_opt:
        from helpers.ssh import set_ssh_log_mode

        set_ssh_log_mode(str(ssh_log_opt))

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


def pytest_runtest_setup(item: pytest.Item) -> None:
    _banner_newline()
    _TEST_LOG.info("========== TEST START %s ==========", item.nodeid)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[Any]):
    outcome = yield
    report = outcome.get_result()
    if report.when != "call":
        return
    # Stash only — logging here runs *after* capture and leaked onto the
    # console even without ``-s``. Emit the banner from teardown instead.
    setattr(item, _OUTCOME_ATTR, str(report.outcome).upper())


def pytest_runtest_teardown(item: pytest.Item, nextitem: pytest.Item | None) -> None:
    del nextitem
    outcome = getattr(item, _OUTCOME_ATTR, "UNKNOWN")
    _banner_newline()
    _TEST_LOG.info("========== TEST END %s [%s] ==========", item.nodeid, outcome)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip protocol/gpfs markers when the run manifest does not cover them."""
    from framework.fixtures.env import get_runtime_context

    ctx = get_runtime_context()
    if not ctx:
        return
    manifest = ctx.get("run_manifest")
    if not isinstance(manifest, dict) or not manifest:
        return
    configured = {str(item) for item in (manifest.get("protocols") or ())}
    scale_clients = manifest.get("scale_clients") or []
    has_gpfs = isinstance(scale_clients, list) and bool(scale_clients)
    zgw = manifest.get("zgw")
    if not isinstance(zgw, dict):
        zgw = manifest.get("zipper")
    has_zgw = isinstance(zgw, dict) and bool(zgw.get("endpoint"))
    for item in items:
        if configured:
            for protocol in ("nfs", "smb", "s3"):
                if item.get_closest_marker(protocol) and protocol not in configured:
                    item.add_marker(
                        pytest.mark.skip(reason=f"{protocol} not in run manifest protocols")
                    )
        if item.get_closest_marker("gpfs") and not has_gpfs:
            item.add_marker(
                pytest.mark.skip(reason="run manifest has no scale_clients (access=gpfs)")
            )
        if item.get_closest_marker("zipper") and not has_zgw:
            item.add_marker(
                pytest.mark.skip(
                    reason="run manifest has no zgw endpoint "
                    "(add services.zgw at deploy or brownfield bring-up)"
                )
            )
