"""Zipper / ZGW S3 multiprotocol (same cases as CES NooBaa ``tests.s3.multiprotocol``).

Markers: ``zipper_multiprotocol``, ``zipper``, ``scale``.

::

    ceph-zypper run-tests ... -m zipper_multiprotocol
    # or all Zipper S3: -m zipper
"""

from __future__ import annotations

import pytest

from tests.s3.multiprotocol.test_s3_posix import *  # noqa: F403

pytestmark = [
    pytest.mark.zipper,
    pytest.mark.zipper_multiprotocol,
    pytest.mark.scale,
    pytest.mark.multiprotocol,
    pytest.mark.gpfs,
]
