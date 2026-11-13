"""Session fixtures. Live tests skip unless the CLI set a runtime context."""

from __future__ import annotations

from typing import Any

import pytest

_RUNTIME: dict[str, Any] | None = None


def set_runtime_context(context: dict[str, Any] | None) -> None:
    global _RUNTIME
    _RUNTIME = context


def get_runtime_context() -> dict[str, Any] | None:
    return _RUNTIME


@pytest.fixture(scope="session")
def env_context() -> dict[str, Any]:
    ctx = get_runtime_context()
    if ctx is None:
        pytest.skip("No runtime context (run via ceph-zypper run-tests)")
    return ctx


@pytest.fixture(scope="session")
def run_manifest(env_context: dict[str, Any]) -> dict[str, Any]:
    manifest = env_context.get("run_manifest")
    if not isinstance(manifest, dict):
        pytest.skip("run manifest is written after deploy")
    return manifest
