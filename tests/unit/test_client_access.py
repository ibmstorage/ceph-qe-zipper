"""Client access=protocol vs access=gpfs validation and provision roles."""

from __future__ import annotations

import pytest

from framework.context.errors import ContextError
from framework.context.loader import ROOT, load_env_context
from framework.context.models import ClientSpec
from framework.context.validate import _validate_client
from library.ibmcloud.fake import FakeCloudProvider
from workflows.infra.ibm_cloud.provision import provision_cluster

HA = ROOT / "deployments/infra/scale/scale-ibm-vpc-ces.yaml"


def test_ha_context_loads_protocol_and_gpfs_clients() -> None:
    env = load_env_context(HA, env_name="access")
    assert env.clients["client-1"].access == "protocol"
    assert env.clients["gpfs-client-1"].access == "gpfs"
    assert not env.clients["gpfs-client-1"].protocols


def test_gpfs_client_rejects_ces_protocols() -> None:
    with pytest.raises(ContextError, match="access=gpfs must not list CES protocols"):
        _validate_client(
            ClientSpec(
                client_id="bad",
                infra="ibm_cloud",
                os_profile="rhel9-default",
                count=1,
                protocols=("nfs",),
                access="gpfs",
            )
        )


def test_provision_assigns_gpfs_client_role() -> None:
    env = load_env_context(HA, env_name="roles")
    cloud = FakeCloudProvider()
    provisioned = provision_cluster(env, "scale-1", cloud)
    by_role = {node.role: node for node in provisioned.clients}
    assert "client" in by_role
    assert "gpfs-client" in by_role
