"""Zipper / ZGW S3 performance (same cases as CES NooBaa ``tests.s3.performance``).

Markers: ``zipper_performance``, ``zipper``, ``scale``.

::

    ceph-zypper run-tests ... -m zipper_performance
    # or all Zipper S3: -m zipper
"""

from __future__ import annotations

import pytest

from tests.s3.performance.test_s3_performance import *  # noqa: F403

pytestmark = [
    pytest.mark.zipper,
    pytest.mark.zipper_performance,
    pytest.mark.scale,
    pytest.mark.performance,
]
