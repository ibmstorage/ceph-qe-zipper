"""VNI names must be unique across the VPC for parallel create."""

from __future__ import annotations

from library.ibmcloud.vpc_api import _is_transient_api_error, _vni_name_for_instance


def test_vni_name_unique_per_instance() -> None:
    n1 = _vni_name_for_instance("test-scale-004-scale-1-n1")
    n2 = _vni_name_for_instance("test-scale-004-scale-1-n2")
    assert n1 != n2
    assert n1.endswith("-vni")
    assert len(n1) <= 63


def test_vni_name_truncates_long_instance_names() -> None:
    long_name = "a" * 80
    assert len(_vni_name_for_instance(long_name)) <= 63


def test_transient_api_error_detects_500() -> None:
    assert _is_transient_api_error(RuntimeError("Error: internal server error, Status code: 500"))
    assert not _is_transient_api_error(RuntimeError("Error: bad request, Status code: 400"))
