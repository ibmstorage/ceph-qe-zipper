"""Zipper / ZGW S3 lifecycle (same cases as CES NooBaa ``tests.s3.lifecycle``).

Markers: ``zipper_lifecycle``, ``zipper``, ``scale``.

::

    ceph-zypper run-tests ... -m zipper_lifecycle
    # or all Zipper S3: -m zipper
"""

from __future__ import annotations

import pytest

from tests.s3.lifecycle.test_s3_lifecycle import *  # noqa: F403

pytestmark = [
    pytest.mark.zipper,
    pytest.mark.zipper_lifecycle,
    pytest.mark.scale,
    pytest.mark.lifecycle,
]
