"""Shared fixtures for unit tests."""

from __future__ import annotations

from pathlib import Path

import yaml


def write_test_credentials(tmp_path: Path) -> Path:
    """Minimal credentials so RHSM-enabled OS profiles and deploy dry-runs work."""
    path = tmp_path / "credentials.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "rhel_subscription": {
                    "org_id": "12345678",
                    "activation_key": "scale-qe-key",
                },
                "ssh_authorized_keys": [],
            }
        ),
        encoding="utf-8",
    )
    return path
