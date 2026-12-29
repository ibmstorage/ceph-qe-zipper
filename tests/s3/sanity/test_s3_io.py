"""P0 CES S3 bucket/object sanity (NooBaa on CES).

Markers: ``sanity``, ``ces``, ``s3``, ``scale``.
TC range: S3-TC-001 … S3-TC-009, S3-TC-015 … S3-TC-019, S3-TC-023 … S3-TC-025 — see ``docs/s3-test-cases/01-sanity.md``.

Cases live in ``tests.s3._sanity_io_cases`` (shared with Zipper/ZGW sanity).
"""

from __future__ import annotations

import pytest

from tests.s3._sanity_io_cases import *  # noqa: F403

pytestmark = [pytest.mark.sanity, pytest.mark.ces, pytest.mark.s3, pytest.mark.scale]
