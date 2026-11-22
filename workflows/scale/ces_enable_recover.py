"""Recover CES protocol enable after spectrumscale deploy hits mmfsEnvLock."""

from __future__ import annotations

import logging
import time

from constants.defaults import (
    CES_ENABLE_ATTEMPTS,
    CES_ENABLE_RETRY_DELAY,
    CES_LOCK_WAIT_ATTEMPTS,
    CES_LOCK_WAIT_DELAY,
    PROTOCOLS,
)
from framework.context.models import ClusterSpec
from helpers.ssh import CommandRunner
from library.scale.mm import MmCes, MmGetCluster
from library.scale.paths import resolve_mm_binary

logger = logging.getLogger(__name__)


def is_ces_env_lock_failure(exc: BaseException) -> bool:
    """True when deploy failed during ``mmces service enable`` on mmfsEnvLock."""
    text = str(exc)
    if "mmces service enable" not in text.lower():
        return False
    return _is_env_lock_text(text)


def parse_enabled_protocols(list_output: str) -> set[str]:
    """Parse ``Enabled services: NFS SMB`` from ``mmces service list`` output."""
    enabled: set[str] = set()
    for line in list_output.splitlines():
        stripped = line.strip()
        if not stripped.lower().startswith("enabled services:"):
            continue
        rest = stripped.split(":", 1)[1]
        for token in rest.replace(",", " ").split():
            name = token.strip().lower()
            if name in PROTOCOLS:
                enabled.add(name)
        break
    return enabled


def recover_ces_protocols_after_lock(
    spec: ClusterSpec,
    runner: CommandRunner,
    host: str,
    *,
    original: BaseException,
) -> None:
    """
    After a classified CES env-lock deploy failure: verify cluster, enable missing
    protocols (up to ``CES_ENABLE_ATTEMPTS``), then confirm ``mmces service list``.
    """
    if not spec.ces.protocols:
        raise original

    logger.warning(
        "spectrumscale deploy failed during CES enable (env lock); "
        "verifying cluster and retrying missing protocols (up to %s attempts, %.0fs apart)",
        CES_ENABLE_ATTEMPTS,
        CES_ENABLE_RETRY_DELAY,
    )

    cluster_bin = resolve_mm_binary(runner, host, "mmlscluster")
    MmGetCluster(runner, host, binary=cluster_bin).query()

    mmces_bin = resolve_mm_binary(runner, host, "mmces")
    ces = MmCes(runner, host, binary=mmces_bin)
    mmcommon_bin = _resolve_mmcommon(runner, host)

    listed = ces.service("list", all_nodes=True)
    missing = _missing_protocols(spec, listed)
    if not missing:
        logger.info(
            "Configured CES protocols already enabled after lock failure; continuing deploy"
        )
        return

    logger.info("CES protocols still missing after deploy failure: %s", ", ".join(missing))
    for protocol in missing:
        _enable_protocol_with_retries(ces, runner, host, protocol, mmcommon_bin=mmcommon_bin)

    listed = ces.service("list", all_nodes=True)
    still_missing = _missing_protocols(spec, listed)
    if still_missing:
        raise RuntimeError(
            f"CES protocol recovery failed; still missing {still_missing} after "
            f"{CES_ENABLE_ATTEMPTS} enable attempts per protocol. "
            f"Original deploy error:\n{original}"
        ) from original

    logger.info("CES protocol recovery succeeded; continuing after spectrumscale deploy")


def _missing_protocols(spec: ClusterSpec, list_output: str) -> list[str]:
    enabled = parse_enabled_protocols(list_output)
    return [protocol for protocol in spec.ces.protocols if protocol not in enabled]


def _is_env_lock_text(text: str) -> bool:
    return "Failed to obtain the local environment update lock" in text or "mmfsEnvLock" in text


def _resolve_mmcommon(runner: CommandRunner, host: str) -> str | None:
    try:
        return resolve_mm_binary(runner, host, "mmcommon")
    except RuntimeError as exc:
        logger.warning("mmcommon unavailable; skipping lock poll (%s)", exc)
        return None


def _wait_for_mmfs_env_lock(
    runner: CommandRunner,
    host: str,
    mmcommon_bin: str | None,
) -> None:
    """Poll ``mmcommon showlocks`` until mmfsEnvLock clears (or attempts exhausted)."""
    if not mmcommon_bin:
        time.sleep(CES_LOCK_WAIT_DELAY)
        return
    for attempt in range(1, CES_LOCK_WAIT_ATTEMPTS + 1):
        try:
            out = runner.run(host, [mmcommon_bin, "showlocks"])
        except RuntimeError as exc:
            logger.debug("mmcommon showlocks failed: %s", exc)
            return
        if "mmfsEnvLock" not in out:
            if attempt > 1:
                logger.info("mmfsEnvLock cleared after wait")
            return
        logger.info(
            "mmfsEnvLock still held (wait %s/%s); sleeping %.0fs",
            attempt,
            CES_LOCK_WAIT_ATTEMPTS,
            CES_LOCK_WAIT_DELAY,
        )
        time.sleep(CES_LOCK_WAIT_DELAY)


def _enable_protocol_with_retries(
    ces: MmCes,
    runner: CommandRunner,
    host: str,
    protocol: str,
    *,
    mmcommon_bin: str | None,
) -> None:
    last: BaseException | None = None
    for attempt in range(1, CES_ENABLE_ATTEMPTS + 1):
        _wait_for_mmfs_env_lock(runner, host, mmcommon_bin)
        try:
            logger.info(
                "mmces service enable %s (attempt %s/%s)",
                protocol.upper(),
                attempt,
                CES_ENABLE_ATTEMPTS,
            )
            ces.service("enable", protocol)
            return
        except RuntimeError as exc:
            last = exc
            text = str(exc)
            retryable = _is_env_lock_text(text)
            if not retryable or attempt >= CES_ENABLE_ATTEMPTS:
                break
            logger.warning(
                "mmces enable %s failed (attempt %s/%s): %s; retrying in %.0fs",
                protocol.upper(),
                attempt,
                CES_ENABLE_ATTEMPTS,
                exc,
                CES_ENABLE_RETRY_DELAY,
            )
            time.sleep(CES_ENABLE_RETRY_DELAY)
    assert last is not None
    raise RuntimeError(
        f"mmces service enable {protocol.upper()} failed after "
        f"{CES_ENABLE_ATTEMPTS} attempts: {last}"
    ) from last
