"""IBM Cloud VPC SSH key name resolution."""

from __future__ import annotations

import pytest

from library.ibmcloud.ssh_keys import ibm_ssh_key_names


def test_ssh_key_names_list() -> None:
    assert ibm_ssh_key_names({"ssh_key_names": ["ceph-qe-sa", "team-key"]}) == [
        "ceph-qe-sa",
        "team-key",
    ]


def test_singular_ssh_key_name_still_works() -> None:
    assert ibm_ssh_key_names({"ssh_key_name": "ceph-qe-sa"}) == ["ceph-qe-sa"]


def test_merges_singular_when_not_already_listed() -> None:
    assert ibm_ssh_key_names({"ssh_key_names": ["ceph-qe-sa"], "ssh_key_name": "extra-key"}) == [
        "ceph-qe-sa",
        "extra-key",
    ]


def test_requires_at_least_one_name() -> None:
    with pytest.raises(ValueError, match="ssh_key_names"):
        ibm_ssh_key_names({})
