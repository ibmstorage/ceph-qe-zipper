"""Zipper accounts: remap CES fixtures + radosgw-admin helper."""

from __future__ import annotations

from typing import Any

import pytest

from library.zgw.admin import RadosgwAdmin, radosgw_admin_from_zipper_info
from tests.s3._zipper_s3_aliases import *  # noqa: F401,F403


@pytest.fixture
def zipper_admin(ssh_runner, zipper_info: dict[str, Any]) -> RadosgwAdmin:
    return radosgw_admin_from_zipper_info(ssh_runner, zipper_info)
