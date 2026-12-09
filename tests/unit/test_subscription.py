"""RHSM registration helpers and prepare_nodes wiring."""

from __future__ import annotations

from pathlib import Path

import pytest

from framework.context.loader import ROOT, load_env_context
from helpers.ssh import RecordingRunner
from library.os.releases import release_id_for_os, subscription_repos_for_os
from library.os.subscription import (
    DEFAULT_RHEL9_REPOS,
    RhsmSpec,
    default_repos_for_major,
    enable_repos_argv,
    register_argv,
)
from tests.unit.support import write_test_credentials
from workflows.scale.bootstrap import prepare_nodes
from workflows.scale.peer_ssh import ensure_mesh_ssh, ensure_mesh_ssh_for_cluster
from workflows.scale.subscription import ensure_subscription

HA = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces.yaml"


def test_register_argv_prefers_activation_key() -> None:
    spec = RhsmSpec(
        enabled=True,
        org_id="12345678",
        activation_key="scale-qe-key",
        repos=DEFAULT_RHEL9_REPOS,
    )
    assert register_argv(spec) == [
        "subscription-manager",
        "register",
        "--org",
        "12345678",
        "--activationkey",
        "scale-qe-key",
        "--force",
    ]


def test_register_argv_username_password() -> None:
    spec = RhsmSpec(
        enabled=True,
        username="rhsm-user",
        password="secret",
        repos=DEFAULT_RHEL9_REPOS,
        auto_attach=True,
    )
    assert register_argv(spec) == [
        "subscription-manager",
        "register",
        "--username",
        "rhsm-user",
        "--password",
        "secret",
        "--force",
        "--auto-attach",
    ]


def test_register_argv_stage_serverurl() -> None:
    spec = RhsmSpec(
        enabled=True,
        username="rhsm-user@example.com",
        password="secret",
        repos=DEFAULT_RHEL9_REPOS,
        auto_attach=True,
        serverurl="subscription.rhn.stage.redhat.com",
        baseurl="http://cdn.stage.redhat.com",
    )
    argv = register_argv(spec)
    assert "--serverurl" in argv
    assert "subscription.rhn.stage.redhat.com" in argv
    assert "--baseurl" in argv
    assert "http://cdn.stage.redhat.com" in argv


def test_enable_repos_argv() -> None:
    assert enable_repos_argv(("rhel-9-for-x86_64-baseos-rpms",)) == [
        "subscription-manager",
        "repos",
        "--enable",
        "rhel-9-for-x86_64-baseos-rpms",
    ]


def test_default_repos_follow_major() -> None:
    assert default_repos_for_major(8)[0] == "rhel-8-for-x86_64-baseos-rpms"
    assert default_repos_for_major(9) == DEFAULT_RHEL9_REPOS
    assert "rhel-10-for-x86_64-appstream-rpms" in default_repos_for_major(10)


def test_release_catalog_loads_rhel9_and_rhel10() -> None:
    assert release_id_for_os({"family": "rhel", "major": 9}) == "rhel-9"
    assert release_id_for_os({"release": "rhel-10", "major": 9}) == "rhel-10"
    repos9 = subscription_repos_for_os({"family": "rhel", "major": 9})
    repos10 = subscription_repos_for_os({"family": "rhel", "major": 10})
    assert "rhel-9-for-x86_64-baseos-rpms" in repos9
    assert "rhel-10-for-x86_64-baseos-rpms" in repos10


def test_context_loads_rhsm_from_os_profile_and_credentials(tmp_path: Path) -> None:
    env = load_env_context(
        HA,
        env_name="rhsm",
        credentials=write_test_credentials(tmp_path),
        installer_export="nfs.lab.example:/export/scale",
    )
    rhsm = env.clusters["scale-1"].resolved["rhsm"]
    assert isinstance(rhsm, RhsmSpec)
    assert rhsm.enabled is True
    assert rhsm.org_id == "12345678"
    assert rhsm.activation_key == "scale-qe-key"
    assert "rhel-9-for-x86_64-baseos-rpms" in rhsm.repos


def test_ensure_subscription_registers_and_enables_repos(tmp_path: Path) -> None:
    env = load_env_context(
        HA,
        env_name="rhsm-run",
        credentials=write_test_credentials(tmp_path),
        installer_export="nfs.lab.example:/export/scale",
    )
    spec = env.clusters["scale-1"]
    for node in spec.nodes:
        node.private_ip = f"10.0.0.{10 + int(node.id[1])}"
    runner = RecordingRunner()
    ensure_subscription(spec, runner)
    assert any(call[1][:2] == ["subscription-manager", "register"] for call in runner.calls)
    assert any(call[1][:2] == ["subscription-manager", "repos"] for call in runner.calls)


def test_prepare_nodes_runs_subscription_before_dnf(tmp_path: Path) -> None:
    env = load_env_context(
        HA,
        env_name="prep",
        credentials=write_test_credentials(tmp_path),
        installer_export="nfs.lab.example:/export/scale",
    )
    spec = env.clusters["scale-1"]
    for index, node in enumerate(spec.nodes):
        node.private_ip = f"10.0.0.{20 + index}"
        node.hostname = f"scale-host-{node.id}"
    runner = RecordingRunner()
    prepare_nodes(spec, runner)
    register_at = next(
        i
        for i, call in enumerate(runner.calls)
        if call[1][:2] == ["subscription-manager", "register"]
    )
    dnf_at = next(i for i, call in enumerate(runner.calls) if call[1][:1] == ["dnf"])
    assert register_at < dnf_at
    assert any(
        call[1][:3] == ["subscription-manager", "repos", "--list-enabled"] for call in runner.calls
    )
    admin = spec.admin_node()
    assert any(
        call[0] == admin.private_ip and call[1][:1] == ["ssh"] and "BatchMode=yes" in call[1]
        for call in runner.calls
    )


def test_ensure_mesh_ssh_is_callable_standalone(tmp_path: Path) -> None:
    env = load_env_context(
        HA,
        env_name="peer-ssh",
        credentials=write_test_credentials(tmp_path),
        installer_export="nfs.lab.example:/export/scale",
    )
    spec = env.clusters["scale-1"]
    for index, node in enumerate(spec.nodes):
        node.private_ip = f"10.0.0.{30 + index}"
        node.hostname = f"peer-{node.id}"
    spec.ces.addresses = ("192.0.2.10", "192.0.2.11", "192.0.2.12")
    runner = RecordingRunner()
    ensure_mesh_ssh_for_cluster(spec, runner)
    assert any(call[1][:1] == ["ssh"] and "BatchMode=yes" in call[1] for call in runner.calls)
    hosts_calls = [
        argv[2]
        for _host, argv in runner.calls
        if len(argv) >= 3 and argv[0] == "bash" and "/etc/hosts" in argv[2]
    ]
    assert hosts_calls
    assert any("192.0.2.10 ces-ip-1" in body for body in hosts_calls)
    assert any("192.0.2.12 ces-ip-3" in body for body in hosts_calls)


def test_ensure_mesh_ssh_accepts_explicit_node_list(tmp_path: Path) -> None:
    env = load_env_context(
        HA,
        env_name="peer-join",
        credentials=write_test_credentials(tmp_path),
        installer_export="nfs.lab.example:/export/scale",
    )
    spec = env.clusters["scale-1"]
    for index, node in enumerate(spec.nodes):
        node.private_ip = f"10.0.0.{40 + index}"
        node.hostname = f"join-{node.id}"
    # Simulate adding a node: pass membership list + key donor (admin).
    runner = RecordingRunner()
    ensure_mesh_ssh(spec.nodes, runner, key_donor=spec.admin_node())
    assert any(call[1][:1] == ["ssh"] and "BatchMode=yes" in call[1] for call in runner.calls)


def test_rhsm_validate_requires_secrets() -> None:
    with pytest.raises(ValueError, match="org_id"):
        RhsmSpec(enabled=True, repos=DEFAULT_RHEL9_REPOS).validate()
