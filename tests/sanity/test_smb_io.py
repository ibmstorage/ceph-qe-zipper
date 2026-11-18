"""Live SMB coverage — skipped until share + auth are wired in deploy."""

from __future__ import annotations

import pytest


@pytest.mark.sanity
@pytest.mark.ces
@pytest.mark.smb
@pytest.mark.scale
def test_smb_io_requires_export_and_auth(configured_protocols: tuple[str, ...]) -> None:
    """Runs only when smb is in the manifest (collection skips otherwise)."""
    assert "smb" in configured_protocols
    pytest.skip(
        "SMB IO requires mmuserauth + mmsmb export; not created by deploy yet. "
        "NFS path is covered in test_nfs_mount.py."
    )
