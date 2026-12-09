"""Resolve ocpvirt auth from credentials.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def ocpvirt_auth(secrets: dict[str, Any]) -> dict[str, str]:
    """
    Return token / CA fields from credentials.

    Accepted shapes (first match wins):
    - accounts.<profile>.ocpvirt.{token,...}
    - ocpvirt-credentials / ocpvirt_credentials / ocpvirt: {token,...}
    - globals.ocpvirt-credentials (cephci-compatible)
    """
    block = _ocpvirt_block(secrets)
    if block and block.get("token"):
        return _normalize(block)
    return {}


def ocpvirt_namespace_from_secrets(secrets: dict[str, Any]) -> str:
    """Return ``ocpvirt.<profile>`` key from credentials (profiles live in infra.yaml)."""
    top = secrets.get("ocpvirt_namespace")
    if isinstance(top, str) and top.strip():
        return top.strip()
    block = _ocpvirt_block(secrets) or {}
    for key in ("namespace", "ocpvirt_namespace", "profile", "infra_profile"):
        value = block.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _ocpvirt_block(secrets: dict[str, Any]) -> dict[str, Any]:
    accounts = secrets.get("accounts")
    if isinstance(accounts, dict):
        for account in accounts.values():
            if not isinstance(account, dict):
                continue
            block = account.get("ocpvirt")
            if isinstance(block, dict) and (block.get("token") or _namespace_keys(block)):
                return dict(block)

    for key in ("ocpvirt-credentials", "ocpvirt_credentials", "ocpvirt"):
        block = secrets.get(key)
        if isinstance(block, dict) and (block.get("token") or _namespace_keys(block)):
            return dict(block)

    globals_block = secrets.get("globals")
    if isinstance(globals_block, dict):
        block = globals_block.get("ocpvirt-credentials") or globals_block.get("ocpvirt_credentials")
        if isinstance(block, dict) and (block.get("token") or _namespace_keys(block)):
            merged = dict(block)
            if not merged.get("ssl_ca_cert") and globals_block.get("ssl_ca_cert"):
                merged["ssl_ca_cert"] = globals_block["ssl_ca_cert"]
            if not merged.get("certificate_authority_data") and globals_block.get(
                "certificate_authority_data"
            ):
                merged["certificate_authority_data"] = globals_block["certificate_authority_data"]
            return merged
    return {}


def _namespace_keys(block: dict[str, Any]) -> bool:
    return any(
        isinstance(block.get(key), str) and str(block.get(key)).strip()
        for key in ("namespace", "ocpvirt_namespace", "profile", "infra_profile")
    )


def load_public_key_lines(paths: list[str]) -> list[str]:
    """Read local .pub files into authorized_keys lines."""
    lines: list[str] = []
    for raw in paths:
        path = Path(raw).expanduser()
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8").strip()
        for line in text.splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                lines.append(line)
    return lines


def _normalize(block: dict[str, Any]) -> dict[str, str]:
    return {
        "token": str(block.get("token") or ""),
        "ssl_ca_cert": str(block.get("ssl_ca_cert") or ""),
        "certificate_authority_data": str(block.get("certificate_authority_data") or ""),
        "private_key_path": str(block.get("private_key_path") or ""),
    }


def resolve_ocpvirt_namespace(cli_value: str, secrets: dict[str, Any]) -> str:
    """Prefer CLI value, else credentials; empty means use context infra_profile."""
    if cli_value and str(cli_value).strip():
        return str(cli_value).strip()
    return ocpvirt_namespace_from_secrets(secrets)
