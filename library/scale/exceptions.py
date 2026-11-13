"""Raised when a Scale CLI verb or flag is outside the documented allowlist."""

from __future__ import annotations


class UnsupportedScaleCommand(ValueError):
    """The verb or flag is not in the supported Scale command set."""
