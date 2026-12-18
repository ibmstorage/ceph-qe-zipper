"""Customer-like Zipper / ZGW S3 end-to-end scenarios.

Markers: ``zipper_e2e``, ``zipper``, ``scale`` (isolation smoke also ``auth``).
Same TCs as CES NooBaa e2e (``tests.s3._e2e_cases``) against the zipper endpoint.

::

    # NooBaa (usual):  -m "s3 and e2e"
    # Zipper:          -m zipper_e2e

    ceph-zypper run-tests \\
      --context deployments/infra/scale/scale-ocpvirt-ces.yaml \\
      --env-name anrao-zgw-scale \\
      -m zipper_e2e
"""

from __future__ import annotations

import pytest

from tests.s3._e2e_cases import *  # noqa: F403

pytestmark = [
    pytest.mark.zipper_e2e,
    pytest.mark.zipper,
    pytest.mark.scale,
]
