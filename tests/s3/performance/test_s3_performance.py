"""Light performance probes (not a full benchmark matrix).

Markers: ``performance``, ``ces``, ``s3``, ``scale``.
TC range: S3-TC-130 … S3-TC-131 — see ``docs/s3-test-cases.md``.
"""

from __future__ import annotations

import statistics
import time

import pytest

from framework.fixtures.s3_io import delete_object, get_object_bytes, put_object_bytes
from tests.s3._support import step

pytestmark = [
    pytest.mark.performance,
    pytest.mark.ces,
    pytest.mark.s3,
    pytest.mark.scale,
]

_ITERS = 8


def _timed_put_get(s3_client, bucket: str, key: str, body: bytes) -> tuple[float, float]:
    t0 = time.perf_counter()
    put_object_bytes(s3_client, bucket, key, body)
    t1 = time.perf_counter()
    got = get_object_bytes(s3_client, bucket, key)
    t2 = time.perf_counter()
    assert got == body
    return (t1 - t0), (t2 - t1)


def test_small_object_latency_probe(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-130: 4 KiB PUT/GET latency probe.

    Objective: Small-object IO succeeds with soft p50 latency ceilings.
    Prerequisites: Common live S3.
    Validates: Each GET == PUT; PUT p50 < 30s; GET p50 < 30s.
    Acceptance: Soft ceilings hold (broken endpoint fails fast); keys deleted.
    """
    body = b"x" * 4096
    put_samples: list[float] = []
    get_samples: list[float] = []
    keys = [f"{s3_object_key}-p{i}" for i in range(_ITERS)]
    try:
        step("Probe 4 KiB PUT/GET latency over %s iterations", _ITERS)
        for key in keys:
            put_s, get_s = _timed_put_get(s3_client, s3_bucket_name, key, body)
            put_samples.append(put_s)
            get_samples.append(get_s)
        step("Confirm PUT and GET p50 stay under 30s")
        put_p50 = statistics.median(put_samples)
        get_p50 = statistics.median(get_samples)
        # Soft ceiling keeps the probe from hanging forever on a broken endpoint.
        assert put_p50 < 30.0, f"PUT p50 too high: {put_p50:.3f}s"
        assert get_p50 < 30.0, f"GET p50 too high: {get_p50:.3f}s"
    finally:
        step("Cleanup: delete probe objects")
        for key in keys:
            try:
                delete_object(s3_client, s3_bucket_name, key)
            except Exception:  # noqa: BLE001
                pass


def test_medium_object_throughput_probe(
    s3_client,
    s3_bucket_name: str,
    s3_object_key: str,
) -> None:
    """S3-TC-131: 1 MiB PUT/GET throughput probe.

    Objective: Medium object round-trip completes within soft time ceilings.
    Prerequisites: Common live S3.
    Validates: GET == PUT; each op < 120s.
    Acceptance: Content match and time ceilings; object deleted.
    """
    body = b"y" * (1024 * 1024)
    key = f"{s3_object_key}-1m"
    try:
        step("Probe 1 MiB PUT/GET throughput")
        put_s, get_s = _timed_put_get(s3_client, s3_bucket_name, key, body)
        step("Confirm PUT and GET each finish under 120s")
        assert put_s < 120.0
        assert get_s < 120.0
    finally:
        step("Cleanup: delete probe object")
        try:
            delete_object(s3_client, s3_bucket_name, key)
        except Exception:  # noqa: BLE001
            pass
