"""ceph-zypper entry point."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from cli.args import Args, parse_args
from framework.context.errors import ContextError
from framework.context.loader import ROOT, load_env_context, load_ibm_runtime, load_ocpvirt_runtime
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
            ocpvirt_namespace=args.ocpvirt_namespace,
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
        infra = args.infra
        infra_profile = args.infra_profile
        if args.ocpvirt_namespace:
            infra = "ocpvirt"
            infra_profile = args.ocpvirt_namespace
        if args.context:
            env = load_env_context(
                args.context,
                env_name=args.env_name,
                configuration=args.configuration or None,
                credentials=args.credentials or None,
                ocpvirt_namespace=args.ocpvirt_namespace,
            )
            cluster = next(iter(env.clusters.values()))
            infra = cluster.infra
            infra_profile = cluster.infra_profile
        if infra == "ocpvirt":
            ocp, auth = load_ocpvirt_runtime(
                configuration=args.configuration or None,
                credentials=args.credentials or None,
                infra_profile=infra_profile,
            )
            teardown_environment(
                args.env_name,
                level=args.level,
                dry_run=args.dry_run,
                infra="ocpvirt",
                ocpvirt=ocp,
                ocpvirt_auth=auth,
            )
        else:
            ibm, os_cfg, api_key = load_ibm_runtime(
                configuration=args.configuration or None,
                credentials=args.credentials or None,
                infra_profile=infra_profile or "qe_eu_scale",
            )
            teardown_environment(
                args.env_name,
                level=args.level,
                dry_run=args.dry_run,
                infra="ibm_cloud",
                ibm=ibm,
                os_cfg=os_cfg,
                api_key=api_key,
            )
    except (ContextError, ValueError, RuntimeError, TimeoutError, OSError) as exc:
        logger.error("%s", exc)
        return 2
    except Exception as exc:  # noqa: BLE001 — cloud SDK ApiException and similar
        logger.error("%s", exc)
        if args.verbose:
            logger.debug("Teardown traceback", exc_info=True)
        return 2
    logger.info(
        "Teardown finished env=%s level=%s dry_run=%s", args.env_name, args.level, args.dry_run
    )
    return 0


def build_run_tests_pytest_argv(args: Args, *, work_dir: str) -> list[str]:
    """Build pytest argv for ``ceph-zypper run-tests``.

    Do not force ``-s`` or ``--log-cli-level``: without ``-s``, pytest capture
    hides console INFO (file ``--log-file`` still gets DEBUG). Pass ``-s``
    (not ``-- -s``) when you want live TEST START / step / SSH / S3 lines.
    Avoid log_cli — it duplicates every INFO line.
    """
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
    # Drop a lone ``--`` from parse_known_args; pytest treats args after ``--``
    # as file paths, so ``… -- -s`` becomes ``file not found: -s``.
    extra = [a for a in args.pytest_args if a != "--"]
    argv.extend(extra)
    return argv


def _run_tests(args: Args) -> int:
    import pytest

    from framework.context.loader import ROOT

    work = args.work_dir or str(ROOT / "work")
    return int(pytest.main(build_run_tests_pytest_argv(args, work_dir=work)))


if __name__ == "__main__":
    sys.exit(main())
