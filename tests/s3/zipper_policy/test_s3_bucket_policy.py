"""Zipper / ZGW S3 policy (same cases as CES NooBaa ``tests.s3.policy``).

Markers: ``zipper_policy``, ``zipper``, ``scale``.

::

    ceph-zypper run-tests ... -m zipper_policy
    # or all Zipper S3: -m zipper
"""

from __future__ import annotations

import pytest

from tests.s3.policy.test_s3_bucket_policy import *  # noqa: F403

pytestmark = [
    pytest.mark.zipper,
    pytest.mark.zipper_policy,
    pytest.mark.scale,
    pytest.mark.auth,
    pytest.mark.security,
    pytest.mark.tier1,
]
