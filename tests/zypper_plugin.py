"""CLI options for ceph-zypper run-tests. Deploy and teardown stay outside pytest."""

from __future__ import annotations

from typing import Any

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--zypper-env-name", action="store", default="")
    parser.addoption("--zypper-context", action="store", default="")


def pytest_configure(config: pytest.Config) -> None:
    from framework.fixtures.env import set_runtime_context

    env_name = str(config.getoption("--zypper-env-name") or "")
    context = str(config.getoption("--zypper-context") or "")
    if env_name:
        runtime: dict[str, Any] = {"env_name": env_name, "context": context}
        set_runtime_context(runtime)
    else:
        set_runtime_context(None)
