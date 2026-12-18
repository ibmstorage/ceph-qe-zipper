"""Zipper / ZGW S3 integrity (same cases as CES NooBaa ``tests.s3.integrity``).

Markers: ``zipper_integrity``, ``zipper``, ``scale``.

::

    ceph-zypper run-tests ... -m zipper_integrity
    # or all Zipper S3: -m zipper
"""

from __future__ import annotations

import pytest

from tests.s3.integrity.test_s3_integrity import *  # noqa: F403

pytestmark = [
    pytest.mark.zipper,
    pytest.mark.zipper_integrity,
    pytest.mark.scale,
    pytest.mark.integrity,
]
