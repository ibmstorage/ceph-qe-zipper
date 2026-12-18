"""Zipper / ZGW S3 auth (same cases as CES NooBaa ``tests.s3.auth``).

Markers: ``zipper_auth``, ``zipper``, ``scale``.

::

    ceph-zypper run-tests ... -m zipper_auth
    # or all Zipper S3: -m zipper
"""

from __future__ import annotations

import pytest

from tests.s3.auth.test_s3_auth_extended import *  # noqa: F403

pytestmark = [
    pytest.mark.zipper,
    pytest.mark.zipper_auth,
    pytest.mark.scale,
    pytest.mark.auth,
]
