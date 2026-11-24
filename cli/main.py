"""ceph-zypper entry point."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from cli.args import Args, parse_args
from framework.context.errors import ContextError
from framework.context.loader import ROOT, load_env_context, load_ibm_runtime
from framework.platforms.scale.deployer import deploy_environment, teardown_environment
from helpers.logging_setup import configure_logging


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure_logging(verbose=args.verbose, log_file=args.log_file, ssh_log=args.ssh_log)
    if args.command == "deploy":
        return _deploy(args)
    if args.command == "teardown":
        return _teardown(args)
    if args.command == "run-tests":
        return _run_tests(args)
    return 2


def _deploy(args: Args) -> int:
    logger = logging.getLogger("ceph-zypper")
    if not args.context:
        logger.error("deploy requires --context")
        return 2
    try:
        env = load_env_context(
            args.context,
            env_name=args.env_name,
            configuration=args.configuration or None,
            credentials=args.credentials or None,
            scale_profile=args.scale_profile,
            installer_export=args.installer_export,
            installer_filename=args.installer_filename,
            installer_source=args.installer_source,
        )
        work_dir = Path(args.work_dir) if args.work_dir else ROOT / "work"
        manifest = deploy_environment(
            env,
            work_dir=work_dir,
            dry_run=args.dry_run,
            fresh=args.fresh,
            ssh_private_key=args.ssh_private_key,
            ssh_public_keys=args.ssh_public_keys,
        )
    except (
        ContextError,
        ValueError,
        FileNotFoundError,
        RuntimeError,
        TimeoutError,
        OSError,
    ) as exc:
        logger.error("%s", exc)
        return 2
    except Exception as exc:  # noqa: BLE001 — IBM SDK ApiException and similar
        logger.error("%s", exc)
        if args.verbose:
            logger.debug("Deploy traceback", exc_info=True)
        return 2
    logger.info(
        "Deploy finished env=%s dry_run=%s manifest=%s",
        args.env_name,
        args.dry_run,
        manifest,
    )
    return 0


def _teardown(args: Args) -> int:
    logger = logging.getLogger("ceph-zypper")
    try:
        ibm, os_cfg, api_key = load_ibm_runtime(
            configuration=args.configuration or None,
            credentials=args.credentials or None,
        )
        teardown_environment(
            args.env_name,
            level=args.level,
            dry_run=args.dry_run,
            ibm=ibm,
            os_cfg=os_cfg,
            api_key=api_key,
        )
    except (ContextError, ValueError, RuntimeError, TimeoutError, OSError) as exc:
        logger.error("%s", exc)
        return 2
    except Exception as exc:  # noqa: BLE001 — IBM SDK ApiException and similar
        logger.error("%s", exc)
        if args.verbose:
            logger.debug("Teardown traceback", exc_info=True)
        return 2
    logger.info(
        "Teardown finished env=%s level=%s dry_run=%s", args.env_name, args.level, args.dry_run
    )
    return 0


def build_run_tests_pytest_argv(args: Args, *, work_dir: str) -> list[str]:
    """Build pytest argv for ``ceph-zypper run-tests`` (live INFO logs by default)."""
    argv = [
        args.suite,
        "--zypper-env-name",
        args.env_name,
        "--zypper-context",
        args.context,
        "--zypper-work-dir",
        work_dir,
    ]
    if args.credentials:
        argv.extend(["--zypper-credentials", args.credentials])
    if args.configuration:
        argv.extend(["--zypper-configuration", args.configuration])
    if args.ssh_log:
        argv.extend(["--ssh-log", args.ssh_log])
    # Without -s, pytest captures stderr so TEST START / step / SSH INFO vanish.
    # Live log CLI shows them without disabling capture entirely. Skip if the
    # caller already set -s or --log-cli-*.
    extra = list(args.pytest_args)
    if not any(
        part == "-s" or part.startswith("--capture") or part.startswith("--log-cli")
        for part in extra
    ):
        argv.extend(["--log-cli-level=INFO"])
    argv.extend(extra)
    return argv


def _run_tests(args: Args) -> int:
    import pytest

    from framework.context.loader import ROOT

    work = args.work_dir or str(ROOT / "work")
    return int(pytest.main(build_run_tests_pytest_argv(args, work_dir=work)))


if __name__ == "__main__":
    sys.exit(main())
