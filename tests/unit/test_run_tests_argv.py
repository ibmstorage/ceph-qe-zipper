"""run-tests pytest argv defaults (live log CLI)."""

from __future__ import annotations

from cli.args import Args
from cli.main import build_run_tests_pytest_argv


def test_run_tests_enables_log_cli_by_default() -> None:
    args = Args(
        command="run-tests",
        env_name="env1",
        context="ctx.yaml",
        suite="tests/s3",
    )
    argv = build_run_tests_pytest_argv(args, work_dir="/tmp/work")
    assert "--log-cli-level=INFO" in argv
    assert argv[0] == "tests/s3"


def test_run_tests_skips_log_cli_when_dash_s() -> None:
    args = Args(
        command="run-tests",
        env_name="env1",
        context="ctx.yaml",
        suite="tests/s3",
        pytest_args=["-s"],
    )
    argv = build_run_tests_pytest_argv(args, work_dir="/tmp/work")
    assert "--log-cli-level=INFO" not in argv
    assert argv[-1] == "-s"


def test_run_tests_respects_explicit_log_cli() -> None:
    args = Args(
        command="run-tests",
        env_name="env1",
        context="ctx.yaml",
        suite="tests/s3",
        pytest_args=["--log-cli-level=WARNING"],
    )
    argv = build_run_tests_pytest_argv(args, work_dir="/tmp/work")
    assert argv.count("--log-cli-level=INFO") == 0
    assert "--log-cli-level=WARNING" in argv
