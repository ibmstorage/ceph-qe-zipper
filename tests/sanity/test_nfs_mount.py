"""Live NFS coverage mounts from a client VSI. This phase only checks the marker."""

from __future__ import annotations

import pytest


@pytest.mark.nfs
@pytest.mark.sanity
def test_nfs_mount_waits_for_a_cluster(env_context: dict[str, object]) -> None:
    pytest.skip("NFS mount checks run after CES deploy")
