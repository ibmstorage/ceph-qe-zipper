"""ceph-zypper entry point."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from cli.args import Args, parse_args
from framework.context.errors import ContextError
from framework.context.loader import ROOT, load_env_context, load_ibm_runtime
from framework.platforms.scale.deployer import deploy_environment, teardown_environment


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    args = parse_args(argv)
    if args.command == "deploy":
        return _deploy(args)
    if args.command == "teardown":
        return _teardown(args)
    if args.command == "run-tests":
        return _run_tests(args.context, args.env_name, args.suite, args.pytest_args)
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
            ssh_private_key=args.ssh_private_key,
            ssh_public_keys=args.ssh_public_keys,
        )
    except (ContextError, ValueError, FileNotFoundError, RuntimeError) as exc:
        logger.error("%s", exc)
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
    except (ContextError, ValueError) as exc:
        logger.error("%s", exc)
        return 2
    logger.info(
        "Teardown finished env=%s level=%s dry_run=%s", args.env_name, args.level, args.dry_run
    )
    return 0


def _run_tests(context: str, env_name: str, suite: str, extra: list[str]) -> int:
    import pytest

    argv = [
        suite,
        "--zypper-env-name",
        env_name,
        "--zypper-context",
        context,
        *extra,
    ]
    return int(pytest.main(argv))


if __name__ == "__main__":
    sys.exit(main())
