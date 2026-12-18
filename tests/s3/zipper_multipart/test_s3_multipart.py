"""Zipper / ZGW S3 multipart (same cases as CES NooBaa ``tests.s3.multipart``).

Markers: ``zipper_multipart``, ``zipper``, ``scale``.

::

    ceph-zypper run-tests ... -m zipper_multipart
    # or all Zipper S3: -m zipper
"""

from __future__ import annotations

import pytest

from tests.s3.multipart.test_s3_multipart import *  # noqa: F403

pytestmark = [
    pytest.mark.zipper,
    pytest.mark.zipper_multipart,
    pytest.mark.scale,
    pytest.mark.multipart,
]
