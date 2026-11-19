"""Each documented verb builds one argv. Unknown verbs never reach the runner."""

from __future__ import annotations

import pytest

from constants.defaults import NodeRole
from helpers.ssh import RecordingRunner
from library.scale.exceptions import UnsupportedScaleCommand
from library.scale.mm import MmCes, MmChfs, MmLsFs, MmNfs, MmRestripeFs, MmUserAuth
from library.scale.spectrumscale import SpectrumScale


def test_setup_and_node_add_flags() -> None:
    runner = RecordingRunner()
    scale = SpectrumScale(runner, "10.0.0.11")
    scale.setup("10.0.0.11", storesecret=True)
    scale.node_add(
        "scale-n1",
        [NodeRole.QUORUM, NodeRole.MANAGER, NodeRole.ADMIN, NodeRole.NSD, NodeRole.PROTOCOL],
    )
    assert runner.calls[0][1] == ["spectrumscale", "setup", "-s", "10.0.0.11", "--storesecret"]
    assert runner.calls[1][1] == [
        "spectrumscale",
        "node",
        "add",
        "scale-n1",
        "--quorum",
        "--manager",
        "-a",
        "-n",
        "-p",
    ]


def test_nsd_add_includes_secondary_when_set() -> None:
    runner = RecordingRunner()
    SpectrumScale(runner, "10.0.0.11").nsd_add(
        primary="scale-n1",
        secondary="scale-n2",
        device="/dev/vdb",
        filesystem="scale_volume",
        failure_group=1,
    )
    assert runner.calls[0][1] == [
        "spectrumscale",
        "nsd",
        "add",
        "-p",
        "scale-n1",
        "-s",
        "scale-n2",
        "-u",
        "dataAndMetadata",
        "-fs",
        "scale_volume",
        "-fg",
        "1",
        "/dev/vdb",
    ]


def test_nsd_add_skips_when_device_already_present() -> None:
    runner = RecordingRunner()
    scale = SpectrumScale(runner, "10.0.0.11")
    kwargs = {
        "primary": "scale-n1",
        "secondary": "scale-n2",
        "device": "/dev/vdb",
        "filesystem": "scale_volume",
        "failure_group": 1,
    }
    scale.nsd_add(**kwargs)
    # Second add must not raise — continue-deploy without --fresh.
    scale.nsd_add(**kwargs)
    assert sum(1 for _, argv in runner.calls if argv[1:3] == ["nsd", "add"]) == 2


def test_enable_rejects_unknown_protocol() -> None:
    scale = SpectrumScale(RecordingRunner(), "10.0.0.11")
    with pytest.raises(UnsupportedScaleCommand, match="hdfs"):
        scale.enable("hdfs")


def test_nsd_usage_desc_only_is_rejected() -> None:
    scale = SpectrumScale(RecordingRunner(), "10.0.0.11")
    with pytest.raises(UnsupportedScaleCommand, match="descOnly"):
        scale.nsd_add(
            primary="n1",
            device="/dev/vdb",
            filesystem="fs",
            failure_group=1,
            usage="descOnly",
        )


def test_config_protocols_joins_addresses() -> None:
    runner = RecordingRunner()
    SpectrumScale(runner, "h").config_protocols(export_ips=["192.0.2.10", "192.0.2.11"])
    assert runner.calls[0][1] == [
        "spectrumscale",
        "config",
        "protocols",
        "-e",
        "192.0.2.10,192.0.2.11",
    ]


def test_runner_rejects_a_shell_string() -> None:
    with pytest.raises(TypeError):
        RecordingRunner().run("host", "spectrumscale node list")  # type: ignore[arg-type]


def test_mm_verbs() -> None:
    runner = RecordingRunner()
    MmCes(runner, "h").service("list")
    MmCes(runner, "h", binary="/usr/lpp/mmfs/bin/mmces").service("list", all_nodes=True)
    MmCes(runner, "h").service("enable", "smb")
    MmCes(runner, "h").address_list()
    MmCes(runner, "h").address_move("192.0.2.10", ces_node="scale-n1")
    MmCes(runner, "h").address_policy("node-affinity")
    MmNfs(runner, "h").export("list")
    MmUserAuth(runner, "h").service_create(data_access_method="file", auth_type="userdefined")
    assert runner.calls[0][1] == ["mmces", "service", "list"]
    assert runner.calls[1][1] == ["/usr/lpp/mmfs/bin/mmces", "service", "list", "-a"]
    assert runner.calls[2][1] == ["mmces", "service", "enable", "SMB"]
    assert runner.calls[3][1] == ["mmces", "address", "list"]
    assert runner.calls[4][1] == [
        "mmces",
        "address",
        "move",
        "--ces-ip",
        "192.0.2.10",
        "--ces-node",
        "scale-n1",
    ]
    assert runner.calls[5][1] == ["mmces", "address", "policy", "node-affinity"]
    assert runner.calls[6][1] == ["mmnfs", "export", "list"]
    assert runner.calls[7][1][0:3] == ["mmuserauth", "service", "create"]
    with pytest.raises(UnsupportedScaleCommand):
        MmCes(runner, "h").service("restart")
    with pytest.raises(UnsupportedScaleCommand):
        MmCes(runner, "h").address_policy("round-robin")
    with pytest.raises(UnsupportedScaleCommand):
        MmNfs(runner, "h").export("change", "/ibm/scale_volume")


def test_mmchfs_and_restripe_replica_argv() -> None:
    runner = RecordingRunner()
    MmChfs(runner, "h").set_replicas("scale_volume", data=2, metadata=2)
    MmRestripeFs(runner, "h").apply_replication("scale_volume")
    MmLsFs(runner, "h").show_replicas("scale_volume")
    assert runner.calls[0][1] == ["mmchfs", "scale_volume", "-r", "2", "-m", "2"]
    assert runner.calls[1][1] == ["mmrestripefs", "scale_volume", "-R"]
    assert runner.calls[2][1] == ["mmlsfs", "scale_volume", "-r", "-R", "-m", "-M"]
