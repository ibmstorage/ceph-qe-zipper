"""Zipper / ZGW S3 versioning (same cases as CES NooBaa ``tests.s3.versioning``).

Markers: ``zipper_versioning``, ``zipper``, ``scale``.

::

    ceph-zypper run-tests ... -m zipper_versioning
    # or all Zipper S3: -m zipper
"""

from __future__ import annotations

import pytest

from tests.s3.versioning.test_s3_versioning import *  # noqa: F403

pytestmark = [
    pytest.mark.zipper,
    pytest.mark.zipper_versioning,
    pytest.mark.scale,
    pytest.mark.versioning,
]
