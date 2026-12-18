"""P0 Zipper (ZGW / RGW NSFS) bucket/object sanity.

Markers: ``zipper_sanity``, ``zipper``, ``scale`` (not bare ``sanity`` — that
stays CES NooBaa). Same TCs as ``tests/s3/sanity`` via ``tests.s3._sanity_io_cases``.

::

    # NooBaa (usual):  -m "s3 and sanity"
    # Zipper:          -m zipper_sanity

    ceph-zypper run-tests \\
      --context deployments/infra/scale/scale-ocpvirt-ces.yaml \\
      --env-name anrao-zgw-scale \\
      -m zipper_sanity
"""

from __future__ import annotations

import pytest

from tests.s3._sanity_io_cases import *  # noqa: F403

pytestmark = [
    pytest.mark.zipper_sanity,
    pytest.mark.zipper,
    pytest.mark.scale,
]
