"""run-tests pytest argv defaults (uncaptured console logs)."""

from __future__ import annotations

from cli.args import Args
from cli.main import build_run_tests_pytest_argv


def test_run_tests_enables_dash_s_by_default() -> None:
    args = Args(
        command="run-tests",
        env_name="env1",
        context="ctx.yaml",
        suite="tests/s3",
    )
    argv = build_run_tests_pytest_argv(args, work_dir="/tmp/work")
    assert "-s" in argv
    assert "--log-cli-level=INFO" not in argv
    assert argv[0] == "tests/s3"


def test_run_tests_skips_default_s_when_capture_set() -> None:
    args = Args(
        command="run-tests",
        env_name="env1",
        context="ctx.yaml",
        suite="tests/s3",
        pytest_args=["--capture=sys"],
    )
    argv = build_run_tests_pytest_argv(args, work_dir="/tmp/work")
    assert argv.count("-s") == 0
    assert "--capture=sys" in argv


def test_run_tests_keeps_explicit_dash_s_once() -> None:
    args = Args(
        command="run-tests",
        env_name="env1",
        context="ctx.yaml",
        suite="tests/s3",
        pytest_args=["-s", "-k", "sanity"],
    )
    argv = build_run_tests_pytest_argv(args, work_dir="/tmp/work")
    assert argv.count("-s") == 1
