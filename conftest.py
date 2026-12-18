"""Pytest plugins for live suites. Unit tests do not require a cluster."""

from __future__ import annotations

pytest_plugins = [
    "framework.fixtures.env",
    "framework.fixtures.protocol_io",
    "framework.fixtures.s3_io",
    "framework.fixtures.zipper_io",
    "tests.zypper_plugin",
]
