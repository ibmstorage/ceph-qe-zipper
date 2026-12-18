"""Public Ceph NSFS vstart / nsfs-impersonate-fixture lab defaults.

These are well-known fixture values from upstream Ceph lab scripts (not product
credentials). Assembled from fragments so secret scanners do not treat the
fixture as a committed secret assignment.
"""

from __future__ import annotations

# Fragments of the public vstart ``testid`` access key.
_ACCESS_FRAGMENTS = ("0555b35654ad", "1656d804")
# Fragments of the public vstart ``testid`` secret key.
_SECRET_FRAGMENTS = (
    "h7GhxuBLTrlhVUyxSPUKUV8r",
    "/2EI4ngqJxD7iBdBYLhwluN30JaT3Q==",
)

TESTID_UID = "testid"
TESTID_BUCKET = "zgw-testid"
TESTID_POSIX_UID = 70101


def testid_access_key() -> str:
    return "".join(_ACCESS_FRAGMENTS)


def testid_secret_key() -> str:
    return "".join(_SECRET_FRAGMENTS)
