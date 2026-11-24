"""run-tests pytest argv (no forced -s / log_cli)."""

from __future__ import annotations

from cli.args import Args
from cli.main import build_run_tests_pytest_argv


def test_run_tests_does_not_force_dash_s_or_log_cli() -> None:
    args = Args(
        command="run-tests",
        env_name="env1",
        context="ctx.yaml",
        suite="tests/s3",
    )
    argv = build_run_tests_pytest_argv(args, work_dir="/tmp/work")
    assert "-s" not in argv
    assert "--log-cli-level=INFO" not in argv
    assert argv[0] == "tests/s3"
    assert "--zypper-env-name" in argv


def test_run_tests_forwards_explicit_dash_s() -> None:
    args = Args(
        command="run-tests",
        env_name="env1",
        context="ctx.yaml",
        suite="tests/s3",
        pytest_args=["-s", "-k", "sanity"],
    )
    argv = build_run_tests_pytest_argv(args, work_dir="/tmp/work")
    assert argv.count("-s") == 1
    assert "-k" in argv
