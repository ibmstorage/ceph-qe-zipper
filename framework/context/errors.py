"""Context validation errors."""

from __future__ import annotations


class ContextError(ValueError):
    """The deployment context or profile merge is not valid."""
