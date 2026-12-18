"""Zipper / ZGW S3 concurrency (same cases as CES NooBaa ``tests.s3.concurrency``).

Markers: ``zipper_concurrency``, ``zipper``, ``scale``.

::

    ceph-zypper run-tests ... -m zipper_concurrency
    # or all Zipper S3: -m zipper
"""

from __future__ import annotations

import pytest

from tests.s3.concurrency.test_s3_concurrency import *  # noqa: F403

pytestmark = [
    pytest.mark.zipper,
    pytest.mark.zipper_concurrency,
    pytest.mark.scale,
    pytest.mark.concurrency,
]
