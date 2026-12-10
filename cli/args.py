"""Argument parsing for ceph-zypper."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field

from constants.defaults import TEARDOWN_LEVELS


@dataclass
class Args:
    command: str
    context: str = ""
    env_name: str = ""
    configuration: str = ""
    credentials: str = ""
    level: str = "all"
    suite: str = "tests/sanity"
    scale_profile: str = ""
    installer_export: str = ""
    installer_filename: str = ""
    installer_source: str = ""
    work_dir: str = ""
    ssh_private_key: str = ""
    ssh_public_keys: list[str] = field(default_factory=list)
    infra: str = "ibm_cloud"
    infra_profile: str = ""
    ocpvirt_namespace: str = ""
    dry_run: bool = False
    fresh: bool = False
    verbose: bool = False
    log_file: str = ""
    ssh_log: str = "summary"
    pytest_args: list[str] = field(default_factory=list)


def parse_args(argv: list[str] | None = None) -> Args:
    parser = argparse.ArgumentParser(
        prog="ceph-zypper",
        description="Deploy, test, and tear down IBM Storage Scale environments.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    deploy = sub.add_parser(
        "deploy",
        help=(
            "Provision cluster (VSIs/VMs + Scale + CES/GPFS) and write "
            "work/context/<env>/run.yaml; also installs zipper on the first "
            "GPFS client when zipper.default.enabled (default true)."
        ),
    )

    _add_common(deploy)
    deploy.add_argument("--env-name", required=True)
    deploy.add_argument(
        "--work-dir",
        default="",
        help="Root for run manifests (default: ./work)",
    )
    deploy.add_argument(
        "--ssh-private-key",
        default="",
        help="SSH private key for the IBM Cloud key injected into VSIs",
    )
    deploy.add_argument(
        "--ssh-public-key",
        action="append",
        default=[],
        dest="ssh_public_keys",
        help=(
            "Local .pub file to append to /root/.ssh/authorized_keys on every VSI "
            "(repeatable). Also set ssh_authorized_keys in credentials.yaml."
        ),
    )
    deploy.add_argument(
        "--dry-run",
        action="store_true",
        help="Use FakeCloudProvider and RecordingRunner; no IBM Cloud or SSH calls",
    )
    deploy.add_argument(
        "--fresh",
        action="store_true",
        help=(
            "Tear down env-name resources first, then create a new cluster. "
            "Without this flag, deploy reuses matching VSI/IP names and continues."
        ),
    )
    deploy.add_argument(
        "--ocpvirt-namespace",
        default="",
        help="OCP Virt profile under ocpvirt in configuration.yaml",
    )

    tests = sub.add_parser("run-tests", help="Run pytest against an environment.")
    _add_common(tests)
    tests.add_argument("--env-name", required=True)
    tests.add_argument("--suite", default="tests/sanity")
    tests.add_argument(
        "--work-dir",
        default="",
        help="Root for run manifests (default: ./work); must match deploy --work-dir",
    )

    teardown = sub.add_parser(
        "teardown",
        help="Tear down by env name prefix. Levels: ces, scale, all.",
    )
    _add_common(teardown)
    teardown.add_argument("--env-name", required=True)
    teardown.add_argument("--level", choices=TEARDOWN_LEVELS, default="all")
    teardown.add_argument(
        "--infra",
        choices=["ibm_cloud", "ocpvirt"],
        default="ibm_cloud",
        help="Cloud backend for teardown when --context is omitted (default: ibm_cloud)",
    )
    teardown.add_argument(
        "--infra-profile",
        default="",
        help="Profile under ibm_cloud or ocpvirt in configuration.yaml",
    )
    teardown.add_argument(
        "--ocpvirt-namespace",
        default="",
        help="OCP Virt profile under ocpvirt in configuration.yaml (implies --infra ocpvirt)",
    )
    teardown.add_argument(
        "--dry-run",
        action="store_true",
        help="Skip live cloud deletes",
    )

    known, extra = parser.parse_known_args(argv)
    return Args(
        command=str(known.command),
        context=str(getattr(known, "context", "") or ""),
        env_name=str(getattr(known, "env_name", "") or ""),
        configuration=str(getattr(known, "configuration", "") or ""),
        credentials=str(getattr(known, "credentials", "") or ""),
        level=str(getattr(known, "level", "all") or "all"),
        suite=str(getattr(known, "suite", "tests/sanity") or "tests/sanity"),
        scale_profile=str(getattr(known, "scale_profile", "") or ""),
        installer_export=str(getattr(known, "installer_export", "") or ""),
        installer_filename=str(getattr(known, "installer_filename", "") or ""),
        installer_source=str(getattr(known, "installer_source", "") or ""),
        work_dir=str(getattr(known, "work_dir", "") or ""),
        ssh_private_key=str(getattr(known, "ssh_private_key", "") or ""),
        ssh_public_keys=[str(item) for item in (getattr(known, "ssh_public_keys", None) or [])],
        infra=str(getattr(known, "infra", "ibm_cloud") or "ibm_cloud"),
        infra_profile=str(getattr(known, "infra_profile", "") or ""),
        ocpvirt_namespace=str(getattr(known, "ocpvirt_namespace", "") or ""),
        dry_run=bool(getattr(known, "dry_run", False)),
        fresh=bool(getattr(known, "fresh", False)),
        verbose=bool(getattr(known, "verbose", False)),
        log_file=str(getattr(known, "log_file", "") or ""),
        ssh_log=str(getattr(known, "ssh_log", "summary") or "summary"),
        pytest_args=extra,
    )


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--context", default="", help="Deployment YAML under deployments/")
    parser.add_argument("--configuration", default="", help="Profile file")
    parser.add_argument("--credentials", default="", help="Credentials YAML")
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="DEBUG logging on the console (log file is always DEBUG when set)",
    )
    parser.add_argument(
        "--log-file",
        default="",
        help="Also write logs to this file path (always DEBUG, including full SSH transcripts)",
    )
    parser.add_argument(
        "--ssh-log",
        choices=["summary", "full"],
        default="summary",
        help=(
            "SSH console style: summary (default) announces before wait, "
            "'Still running' every 30s, then compact response/exit; "
            "full also streams stdout/stderr line-by-line live. "
            "Override with ZYPPER_SSH_LOG=summary|full."
        ),
    )
    parser.add_argument(
        "--scale-profile",
        default="",
        help="Override the context scale_profile (for example scale-6.0-dev)",
    )
    parser.add_argument(
        "--installer-source",
        choices=["nfs", "http", "local"],
        default="",
        help="Where the installer is fetched from. local is a file or folder on this machine.",
    )
    parser.add_argument(
        "--installer-export",
        default="",
        help=(
            "NFS export, HTTP URL, or a file or folder on this machine. "
            "An existing local path is uploaded to the admin node."
        ),
    )
    parser.add_argument(
        "--installer-filename",
        default="",
        help="Installer file name when the location is a folder that holds more than one",
    )
