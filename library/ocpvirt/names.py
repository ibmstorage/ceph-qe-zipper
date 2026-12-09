"""Kubernetes DNS-1123 name helpers."""

from __future__ import annotations

import re


def sanitize_k8s_name(name: str, *, max_len: int = 63) -> str:
    """Lowercase, replace invalid chars, trim to DNS-1123 label length."""
    cleaned = re.sub(r"[^a-z0-9-]", "-", name.lower())
    cleaned = re.sub(r"-+", "-", cleaned).strip("-")
    if not cleaned:
        raise ValueError(f"cannot sanitize empty Kubernetes name from {name!r}")
    return cleaned[:max_len].rstrip("-")


def cloudinit_secret_name(vm_name: str) -> str:
    return f"{vm_name}-cloudinit"[:63].rstrip("-")
