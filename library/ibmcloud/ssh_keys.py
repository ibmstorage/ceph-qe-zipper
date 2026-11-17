"""Resolve IBM Cloud VPC SSH key names from an ibm_cloud profile."""

from __future__ import annotations

from typing import Any


def ibm_ssh_key_names(ibm: dict[str, Any]) -> list[str]:
    """Return unique VPC SSH key names to attach at VSI create.

    Prefer ``ssh_key_names`` (list). A single ``ssh_key_name`` still works.
    At least one name is required. Names must already exist in IBM Cloud.
    """
    names: list[str] = []
    raw_list = ibm.get("ssh_key_names")
    if isinstance(raw_list, list):
        names.extend(str(item).strip() for item in raw_list if str(item).strip())
    elif isinstance(raw_list, str) and raw_list.strip():
        names.append(raw_list.strip())
    singular = ibm.get("ssh_key_name")
    if isinstance(singular, str) and singular.strip() and singular.strip() not in names:
        names.append(singular.strip())
    if not names:
        raise ValueError(
            "ibm_cloud profile needs ssh_key_names (list) or ssh_key_name "
            "(IBM Cloud VPC keys already registered in the account)"
        )
    return names
