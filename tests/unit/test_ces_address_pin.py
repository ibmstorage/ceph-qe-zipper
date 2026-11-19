"""CES address pin to VPC secondary layout."""

from __future__ import annotations

import pytest

from helpers.ssh import RecordingRunner
from tests.unit.test_toolkit import _fill
from workflows.scale.ces_address_pin import (
    parse_ces_address_owners,
    pin_ces_addresses_to_vpc_layout,
)

_LIST_SAMPLE = """
Address             Node            Attributes
-----------------------------------------------
192.0.2.10          scale-n2
192.0.2.11          scale-n3
192.0.2.12          scale-n1
"""


def test_parse_ces_address_owners() -> None:
    assert parse_ces_address_owners(_LIST_SAMPLE) == {
        "192.0.2.10": "scale-n2",
        "192.0.2.11": "scale-n3",
        "192.0.2.12": "scale-n1",
    }
    assert parse_ces_address_owners("") == {}
    assert parse_ces_address_owners("Address Node\n---\n") == {}


def test_pin_moves_mismatched_and_sets_node_affinity() -> None:
    spec = _fill()
    runner = RecordingRunner()
    runner._ces_address_owners = {
        "192.0.2.10": "scale-n2",
        "192.0.2.11": "scale-n3",
        "192.0.2.12": "scale-n1",
    }
    pin_ces_addresses_to_vpc_layout(spec, runner, "10.0.0.14")
    moves = [
        call[1]
        for call in runner.calls
        if call[1][:3] == ["/usr/lpp/mmfs/bin/mmces", "address", "move"]
    ]
    assert moves == [
        [
            "/usr/lpp/mmfs/bin/mmces",
            "address",
            "move",
            "--ces-ip",
            "192.0.2.10",
            "--ces-node",
            "scale-n1",
        ],
        [
            "/usr/lpp/mmfs/bin/mmces",
            "address",
            "move",
            "--ces-ip",
            "192.0.2.11",
            "--ces-node",
            "scale-n2",
        ],
        [
            "/usr/lpp/mmfs/bin/mmces",
            "address",
            "move",
            "--ces-ip",
            "192.0.2.12",
            "--ces-node",
            "scale-n3",
        ],
    ]
    assert [
        "/usr/lpp/mmfs/bin/mmces",
        "address",
        "policy",
        "node-affinity",
    ] in [call[1] for call in runner.calls]
    assert runner._ces_address_owners == {
        "192.0.2.10": "scale-n1",
        "192.0.2.11": "scale-n2",
        "192.0.2.12": "scale-n3",
    }


def test_pin_skips_move_when_already_aligned() -> None:
    spec = _fill()
    runner = RecordingRunner()
    runner._ces_address_owners = {
        "192.0.2.10": "scale-n1",
        "192.0.2.11": "scale-n2",
        "192.0.2.12": "scale-n3",
    }
    pin_ces_addresses_to_vpc_layout(spec, runner, "10.0.0.14")
    moves = [
        call[1]
        for call in runner.calls
        if len(call[1]) >= 3 and call[1][1:3] == ["address", "move"]
    ]
    assert moves == []
    assert [
        "/usr/lpp/mmfs/bin/mmces",
        "address",
        "policy",
        "node-affinity",
    ] in [call[1] for call in runner.calls]


def test_pin_rejects_address_count_mismatch() -> None:
    spec = _fill()
    spec.ces.addresses = ("192.0.2.10", "192.0.2.11")
    with pytest.raises(RuntimeError, match="2 addresses vs 3 protocol nodes"):
        pin_ces_addresses_to_vpc_layout(spec, RecordingRunner(), "10.0.0.14")
