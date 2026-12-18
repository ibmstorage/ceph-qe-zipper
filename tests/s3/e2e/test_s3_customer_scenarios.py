"""Customer-like CES S3 end-to-end scenarios (NooBaa).

Markers: ``e2e``, ``ces``, ``s3``, ``scale`` (isolation smoke also ``auth``).
TC range: S3-TC-020 … S3-TC-021 — see ``docs/s3-test-cases.md``.

Cases live in ``tests.s3._e2e_cases`` (shared with Zipper/ZGW e2e).
"""

from __future__ import annotations

import pytest

from tests.s3._e2e_cases import *  # noqa: F403

pytestmark = [pytest.mark.e2e, pytest.mark.ces, pytest.mark.s3, pytest.mark.scale]
