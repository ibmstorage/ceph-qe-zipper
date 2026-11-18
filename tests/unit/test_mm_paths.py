"""mm binary resolution must not fall back to a bare name before install."""

from __future__ import annotations

import pytest

from helpers.ssh import RecordingRunner
from library.scale.paths import resolve_mm_binary


def test_resolve_mmlscluster_prefers_absolute_path() -> None:
    runner = RecordingRunner()
    path = resolve_mm_binary(runner, "10.0.0.1", "mmlscluster")
    assert path == "/usr/lpp/mmfs/bin/mmlscluster"


def test_resolve_mmgetcluster_maps_to_mmlscluster() -> None:
    runner = RecordingRunner()
    path = resolve_mm_binary(runner, "10.0.0.1", "mmgetcluster")
    assert path == "/usr/lpp/mmfs/bin/mmlscluster"


def test_resolve_mm_binary_raises_when_missing() -> None:
    class MissingBinRunner(RecordingRunner):
        def run(self, host: str, argv: list[str]) -> str:
            if argv[:2] == ["test", "-x"] and "/usr/lpp/mmfs/bin/" in argv[-1]:
                raise RuntimeError(f"SSH {host} failed (1): test -x {argv[-1]}")
            return super().run(host, argv)

    with pytest.raises(RuntimeError, match="none of"):
        resolve_mm_binary(MissingBinRunner(), "10.0.0.1", "mmlscluster")
