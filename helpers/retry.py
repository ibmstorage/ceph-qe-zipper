"""Small retry helper for flaky guest operations (RHSM, SSH)."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


def retry(
    fn: Callable[[], T],
    *,
    attempts: int = 3,
    delay_seconds: float = 5.0,
    what: str = "operation",
) -> T:
    """Run fn up to attempts times. Re-raises the last error after the final try."""
    if attempts < 1:
        raise ValueError("attempts must be >= 1")
    last: BaseException | None = None
    for index in range(1, attempts + 1):
        try:
            return fn()
        except BaseException as exc:
            last = exc
            if index >= attempts:
                break
            logger.warning(
                "%s failed (attempt %s/%s): %s; retrying in %.1fs",
                what,
                index,
                attempts,
                exc,
                delay_seconds,
            )
            time.sleep(delay_seconds)
    assert last is not None
    raise RuntimeError(f"{what} failed after {attempts} attempts: {last}") from last
