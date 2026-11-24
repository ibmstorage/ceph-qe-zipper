"""Light performance probes (not a full benchmark suite)."""

from __future__ import annotations

import statistics
import time

import pytest

from framework.fixtures.s3_io import delete_object, get_object_bytes, put_object_bytes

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
    """4 KiB PUT/GET latency sample (records p50; asserts operations succeed)."""
    body = b"x" * 4096
    put_samples: list[float] = []
    get_samples: list[float] = []
    keys = [f"{s3_object_key}-p{i}" for i in range(_ITERS)]
    try:
        for key in keys:
            put_s, get_s = _timed_put_get(s3_client, s3_bucket_name, key, body)
            put_samples.append(put_s)
            get_samples.append(get_s)
        put_p50 = statistics.median(put_samples)
        get_p50 = statistics.median(get_samples)
        # Soft ceiling keeps the probe from hanging forever on a broken endpoint.
        assert put_p50 < 30.0, f"PUT p50 too high: {put_p50:.3f}s"
        assert get_p50 < 30.0, f"GET p50 too high: {get_p50:.3f}s"
    finally:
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
    """1 MiB PUT/GET completes and returns matching bytes."""
    body = b"y" * (1024 * 1024)
    key = f"{s3_object_key}-1m"
    try:
        put_s, get_s = _timed_put_get(s3_client, s3_bucket_name, key, body)
        assert put_s < 120.0
        assert get_s < 120.0
    finally:
        try:
            delete_object(s3_client, s3_bucket_name, key)
        except Exception:  # noqa: BLE001
            pass
