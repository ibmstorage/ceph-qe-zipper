"""The toolkit sequence is the documented verb order, driven by ClusterSpec."""

from __future__ import annotations

from framework.context.loader import ROOT, load_env_context
from framework.context.models import ClusterSpec
from helpers.ssh import RecordingRunner
from library.os.prereqs import prereq_packages
from workflows.scale.toolkit import execute_toolkit

HA = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces.yaml"
SCALE_BIN = "/usr/lpp/mmfs/6.0.1.2/ansible-toolkit/spectrumscale"
MM_BIN = "/usr/lpp/mmfs/bin/mmlscluster"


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
    # Resolve absolute toolkit binary before setup (PATH is not shared across SSH).
    assert any(
        call[0] == "bash" and "ansible-toolkit/spectrumscale" in call[2]
        for call in argv
        if call and call[0] == "bash"
    )
    setup = next(item for item in argv if item[1:3] == ["setup", "-s"])
    assert setup == [SCALE_BIN, "setup", "-s", "10.0.0.14", "--storesecret"]
    assert setup[0].endswith("/spectrumscale")
    assert argv[argv.index(setup) + 1][-2:] == ["-n", "-p"]
    assert [
        SCALE_BIN,
        "config",
        "protocols",
        "-e",
        "192.0.2.10,192.0.2.11,192.0.2.12",
    ] in argv
    assert [SCALE_BIN, "config", "gpfs", "-c", "scale-n4_cluster"] in argv
    assert [SCALE_BIN, "enable", "nfs"] in argv
    assert [SCALE_BIN, "enable", "smb"] in argv
    assert [SCALE_BIN, "config", "perfmon", "-r", "on"] in argv
    assert [SCALE_BIN, "callhome", "disable"] in argv
    assert argv[-1] == [MM_BIN]
    # After deploy: pin CES IPs to protocol_nodes[i] + node-affinity (VPC static bind).
    assert ["/usr/lpp/mmfs/bin/mmces", "address", "list"] in argv
    assert [
        "/usr/lpp/mmfs/bin/mmces",
        "address",
        "policy",
        "node-affinity",
    ] in argv
    assert runner._ces_address_owners == {
        "192.0.2.10": "scale-n1",
        "192.0.2.11": "scale-n2",
        "192.0.2.12": "scale-n3",
    }
    # HA context has replicas 2/2 → mmchfs + mmrestripefs after deploy.
    assert ["/usr/lpp/mmfs/bin/mmchfs", "scale_volume", "-r", "2", "-m", "2"] in argv
    assert ["/usr/lpp/mmfs/bin/mmrestripefs", "scale_volume", "-R"] in argv
    assert ["/usr/lpp/mmfs/bin/mmlsfs", "scale_volume", "-r", "-R", "-m", "-M"] in argv
    nsd = [item for item in argv if item[1:3] == ["nsd", "add"]]
    # Three NSD nodes × three data volumes each; nsd_access=local → no -s.
    assert len(nsd) == 9
    assert "-s" not in nsd[0]
    assert nsd[0][nsd[0].index("-p") + 1] == "scale-n1"
    gui = [item for item in argv if item[:4] == [SCALE_BIN, "node", "add", "scale-n4"]]
    assert gui == [[SCALE_BIN, "node", "add", "scale-n4", "--quorum", "-a", "-g"]]


def test_prereq_packages_pin_the_running_kernel() -> None:
    packages = prereq_packages("5.14.0-570.el9")
    assert packages[0] == "kernel-devel-5.14.0-570.el9"
    assert "rpcbind" in packages
    assert "nftables" in packages
    assert "bzip2" in packages
    assert "--skip-broken" not in packages
