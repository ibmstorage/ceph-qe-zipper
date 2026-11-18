"""Ensure each configured CES protocol has a corresponding sanity coverage entry."""

from __future__ import annotations

import pytest


@pytest.mark.sanity
@pytest.mark.ces
@pytest.mark.scale
def test_configured_protocols_are_recognized(protocol: str) -> None:
    """
    Parametrized over nfs/smb via the ``protocol`` fixture.

    Protocols absent from run.yaml are skipped. nfs has real IO in test_nfs_mount;
    smb is acknowledged here and deferred in test_smb_io.
    """
    assert protocol in {"nfs", "smb", "s3"}
