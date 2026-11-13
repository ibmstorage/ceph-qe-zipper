"""The toolkit sequence is the documented verb order, driven by ClusterSpec."""

from __future__ import annotations

from framework.context.loader import ROOT, load_env_context
from framework.context.models import ClusterSpec
from helpers.ssh import RecordingRunner
from library.os.prereqs import prereq_packages
from workflows.scale.toolkit import execute_toolkit

HA = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces.yaml"


def _fill(env_name: str = "unit") -> ClusterSpec:
    env = load_env_context(HA, env_name=env_name)
    spec = env.clusters["scale-1"]
    addresses = ("192.0.2.10", "192.0.2.11", "192.0.2.12")
    spec.ces.addresses = addresses
    for index, node in enumerate(spec.nodes, start=11):
        node.hostname = f"scale-n{node.id[-1]}"
        node.private_ip = f"10.0.0.{index}"
        for volume in node.volumes:
            volume.device = "/dev/vdb"
    return spec


def test_toolkit_argv_for_ha_context() -> None:
    spec = _fill()
    runner = RecordingRunner()
    execute_toolkit(spec, runner)
    argv = [call[1] for call in runner.calls]
    # Admin (and GUI) lives on n4; setup -s uses that node's private IP.
    assert argv[0] == ["spectrumscale", "setup", "-s", "10.0.0.14", "--storesecret"]
    assert argv[1][-2:] == ["-n", "-p"]
    assert [
        "spectrumscale",
        "config",
        "protocols",
        "-e",
        "192.0.2.10,192.0.2.11,192.0.2.12",
    ] in argv
    assert ["spectrumscale", "config", "gpfs", "-c", "scale-n4_cluster"] in argv
    assert ["spectrumscale", "enable", "nfs"] in argv
    assert ["spectrumscale", "enable", "smb"] in argv
    assert ["spectrumscale", "config", "perfmon", "-r", "on"] in argv
    assert ["spectrumscale", "callhome", "disable"] in argv
    assert argv[-1] == ["mmgetcluster"]
    nsd = [item for item in argv if item[1:3] == ["nsd", "add"]]
    # Three NSD nodes × three data volumes each.
    assert len(nsd) == 9
    assert "-s" in nsd[0]
    assert "scale-n2" in nsd[0]
    gui = [item for item in argv if item[:4] == ["spectrumscale", "node", "add", "scale-n4"]]
    assert gui == [["spectrumscale", "node", "add", "scale-n4", "--quorum", "-a", "-g"]]


def test_prereq_packages_pin_the_running_kernel() -> None:
    packages = prereq_packages("5.14.0-570.el9")
    assert packages[0] == "kernel-devel-5.14.0-570.el9"
    assert "rpcbind" in packages
    assert "--skip-broken" not in packages
