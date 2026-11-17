"""Run independent per-host work concurrently."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")
R = TypeVar("R")


def run_parallel(
    items: Sequence[T],
    fn: Callable[[T], R],
    *,
    label: Callable[[T], str],
    what: str,
    max_workers: int | None = None,
) -> list[R]:
    """
    Apply fn to each item in a thread pool. Collect all failures, then raise
    one RuntimeError that cites the first error (same pattern as VSI provision).
    """
    if not items:
        return []
    if len(items) == 1:
        return [fn(items[0])]
    workers = min(max_workers or len(items), len(items))
    logger.info("%s: running %s task(s) in parallel (workers=%s)", what, len(items), workers)
    results: list[R] = []
    errors: list[tuple[str, BaseException]] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(fn, item): label(item) for item in items}
        for future in as_completed(futures):
            name = futures[future]
            try:
                results.append(future.result())
            except BaseException as exc:  # noqa: BLE001 — collect all failures
                logger.error("%s failed for %s: %s", what, name, exc)
                errors.append((name, exc))
    if errors:
        name, first = errors[0]
        raise RuntimeError(
            f"{what} failed for {len(errors)} item(s); first ({name}): {first}"
        ) from first
    return results
