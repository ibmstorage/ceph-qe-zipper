"""Apply RHSM registration on Scale (and optionally client) nodes over SSH."""

from __future__ import annotations

import logging

from framework.context.models import ClusterSpec
from helpers.parallel import run_parallel
from helpers.retry import retry
from helpers.ssh import CommandRunner
from library.os.subscription import RhsmSpec, attach_argv, enable_repos_argv, register_argv

logger = logging.getLogger(__name__)

_RHSM_ATTEMPTS = 3
_RHSM_DELAY = 8.0


def ensure_subscription(spec: ClusterSpec, runner: CommandRunner) -> None:
    """Register each Scale node when the OS profile enables RHSM."""
    hosts = [(node.name, node.private_ip) for node in spec.nodes if node.private_ip]
    ensure_subscription_on_hosts(spec, runner, hosts)


def ensure_subscription_on_hosts(
    spec: ClusterSpec,
    runner: CommandRunner,
    hosts: list[tuple[str, str]],
) -> None:
    """Register the given (name, private_ip) hosts when RHSM is enabled."""
    rhsm = _rhsm_from_spec(spec)
    if rhsm is None or not rhsm.enabled:
        return
    try:
        rhsm.validate()
    except ValueError as exc:
        raise RuntimeError(
            f"{spec.os_profile}: subscription.enabled is true but RHSM credentials "
            f"are incomplete ({exc}). Set rhel_subscription in credentials.yaml."
        ) from exc
    if not hosts:
        return
    run_parallel(
        hosts,
        lambda item: _ensure_host(item[0], item[1], runner, rhsm),
        label=lambda item: item[0],
        what="RHSM registration",
    )


def _rhsm_from_spec(spec: ClusterSpec) -> RhsmSpec | None:
    raw = spec.resolved.get("rhsm")
    if raw is None:
        return None
    if isinstance(raw, RhsmSpec):
        return raw
    if not isinstance(raw, dict):
        raise ValueError("resolved rhsm must be a RhsmSpec or dict")
    return RhsmSpec(
        enabled=bool(raw.get("enabled")),
        org_id=str(raw.get("org_id") or ""),
        activation_key=str(raw.get("activation_key") or ""),
        username=str(raw.get("username") or ""),
        password=str(raw.get("password") or ""),
        repos=tuple(str(item) for item in (raw.get("repos") or ())),
        auto_attach=bool(raw.get("auto_attach", True)),
        serverurl=str(raw.get("serverurl") or ""),
        baseurl=str(raw.get("baseurl") or ""),
    )


def _ensure_host(name: str, host: str, runner: CommandRunner, rhsm: RhsmSpec) -> None:
    if _identity_ok(runner, host):
        logger.info("RHSM already registered on %s", name)
    else:
        logger.info("Registering %s with subscription-manager", name)
        retry(
            lambda: runner.run(host, register_argv(rhsm)),
            attempts=_RHSM_ATTEMPTS,
            delay_seconds=_RHSM_DELAY,
            what=f"RHSM register on {name}",
        )
        # Activation keys attach on register; username/password may need attach --auto.
        if rhsm.auto_attach and not (rhsm.org_id and rhsm.activation_key):
            logger.info("Attaching subscription on %s", name)
            retry(
                lambda: runner.run(host, attach_argv()),
                attempts=_RHSM_ATTEMPTS,
                delay_seconds=_RHSM_DELAY,
                what=f"RHSM attach on {name}",
            )
        if not _identity_ok(runner, host):
            raise RuntimeError(
                f"{name}: subscription-manager register finished but identity is missing"
            )
    logger.info("Enabling RHSM repos on %s: %s", name, ", ".join(rhsm.repos))
    retry(
        lambda: runner.run(host, enable_repos_argv(rhsm.repos)),
        attempts=_RHSM_ATTEMPTS,
        delay_seconds=_RHSM_DELAY,
        what=f"RHSM repos enable on {name}",
    )
    _assert_repos_present(runner, host, name)
    _assert_repos_enabled(runner, host, name, rhsm.repos)


def _identity_ok(runner: CommandRunner, host: str) -> bool:
    try:
        runner.run(host, ["subscription-manager", "identity"])
        return True
    except RuntimeError:
        return False


def _assert_repos_present(runner: CommandRunner, host: str, name: str) -> None:
    # Fail early with a clear message when BYOL still has no package sources.
    try:
        out = runner.run(
            host,
            ["bash", "-lc", "ls /etc/yum.repos.d/*.repo 2>/dev/null | head -5"],
        )
    except RuntimeError as exc:
        raise RuntimeError(
            f"{name}: subscription-manager finished but yum repos are still missing"
        ) from exc
    if not out.strip():
        raise RuntimeError(
            f"{name}: no files under /etc/yum.repos.d after RHSM enable; "
            "check rhel_subscription credentials and configs/os/<release>.yaml repos"
        )


def _assert_repos_enabled(
    runner: CommandRunner,
    host: str,
    name: str,
    repos: tuple[str, ...],
) -> None:
    """Confirm each requested repo id is listed as enabled."""
    listed = runner.run(host, ["subscription-manager", "repos", "--list-enabled"])
    missing = [repo for repo in repos if repo not in listed]
    if missing:
        raise RuntimeError(
            f"{name}: RHSM repos not enabled after retries: {', '.join(missing)}. "
            f"subscription-manager repos --list-enabled output:\n{listed}"
        )
    logger.info("Verified enabled RHSM repos on %s", name)
