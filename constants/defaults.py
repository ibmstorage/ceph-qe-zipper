"""Timeouts and volume defaults for IBM Cloud VSIs."""

from __future__ import annotations

import enum

TAG_ENV = "zypper-env"
TAG_CLUSTER = "zypper-cluster"
TAG_ROLE = "zypper-role"

TEARDOWN_LEVELS = ("ces", "scale", "all")

PROTOCOLS = ("nfs", "smb", "s3")

# How a client VSI consumes the cluster (never both on one host).
# protocol = CES NFS/SMB/S3; gpfs = Scale client join + POSIX mount.
CLIENT_ACCESS = ("protocol", "gpfs")

NSD_USAGES = ("dataAndMetadata", "dataOnly", "metadataOnly")

# How block devices are attached for NSD layout (not filesystem replica count).
# local  = shared-nothing (one node owns the disk; no NSD -s)
# shared = same LUN visible on primary + secondary (NSD -s allowed)
NSD_ACCESS = ("local", "shared")


DEFAULT_VOLUME_PROFILE = "10iops-tier"
TIMEOUT_VSI_RUNNING = 900
TIMEOUT_SSH = 600
TIMEOUT_VSI_DELETED = 900
TEARDOWN_DELETE_ATTEMPTS = 12
TEARDOWN_DELETE_DELAY = 10.0
CREATE_VSI_ATTEMPTS = 4
CREATE_VSI_RETRY_DELAY = 5.0
SSH_POLL_INTERVAL = 10
VSI_POLL_INTERVAL = 15
# Parallel create/SSH wait workers for Scale + client VSIs.
PROVISION_MAX_WORKERS = 8

# CES enable recovery after spectrumscale deploy hits mmfsEnvLock (Scale lock wait ~30s).
CES_ENABLE_ATTEMPTS = 3
CES_ENABLE_RETRY_DELAY = 30.0
CES_LOCK_WAIT_ATTEMPTS = 6
CES_LOCK_WAIT_DELAY = 10.0

# CES S3 (NooBaa NSFS) lab defaults after spectrumscale enable s3 / deploy.
# Scale defaults ALLOW_HTTP=false (HTTPS on 6443). Lab enables HTTP on 6001 for tests.
S3_DEFAULT_PORT = 6001
S3_DEFAULT_SSL_PORT = 6443
S3_ACCOUNT_NAME = "zypper-s3"
S3_BUCKET_NAME = "zypper-test"
S3_ACCOUNT_UID = 9101
S3_ACCOUNT_GID = 9101
# Relative to filesystem.mount (e.g. /ibm/scale_volume/s3).
S3_BUCKETS_SUBDIR = "s3"
# Light account-scale suite default (parameterizable in tests).
S3_ACCOUNT_SCALE_N = 10


class NodeRole(enum.StrEnum):
    """Installation-toolkit node roles. Flags are applied in this order.

    ``ZGW`` is a zypper placement marker only (not a spectrumscale node flag).
    """

    QUORUM = "quorum"
    MANAGER = "manager"
    ADMIN = "admin"
    NSD = "nsd"
    PROTOCOL = "protocol"
    GUI = "gui"
    ZGW = "zgw"


ROLE_FLAGS: tuple[tuple[NodeRole, str], ...] = (
    (NodeRole.QUORUM, "--quorum"),
    (NodeRole.MANAGER, "--manager"),
    (NodeRole.ADMIN, "-a"),
    (NodeRole.NSD, "-n"),
    (NodeRole.PROTOCOL, "-p"),
    (NodeRole.GUI, "-g"),
)
