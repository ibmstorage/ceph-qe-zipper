"""Render the remote ZGW bring-up bash script (source-build + daemon)."""

from __future__ import annotations

import shlex

from library.zgw.config import ZgwBringupSpec
from library.zgw.testid_defaults import (
    TESTID_BUCKET,
    TESTID_POSIX_UID,
    TESTID_UID,
    testid_access_key,
    testid_secret_key,
)


def render_bringup_script(spec: ZgwBringupSpec, *, gpfs_root: str) -> str:
    """
    Lab flow: clone → cmake (once) → ninja radosgw → prep → vstart →
    re-exec as ``rgwnsfs`` with impersonation. Does **not** build an RPM.
    """
    if not gpfs_root.strip():
        raise ValueError("gpfs_root is required (e.g. /ibm/scale_volume/rgw-nsfs)")
    repo = shlex.quote(spec.repo_url)
    branch = shlex.quote(spec.branch)
    src = shlex.quote(spec.src_dir)
    build = shlex.quote(f"{spec.src_dir}/build")
    root = shlex.quote(gpfs_root)
    nsfs = shlex.quote(f"{gpfs_root.rstrip('/')}/root")
    adopt = shlex.quote(spec.adopt_cfg) if spec.adopt_cfg.strip() else '""'
    user = shlex.quote(spec.rgw_user)
    uid = int(spec.rgw_uid)
    port = int(spec.port)
    ssl_port = int(spec.ssl_port)
    jobs = int(spec.ninja_jobs)
    # 0 → auto max(1, nproc/2) on the remote host.
    jobs_export = str(jobs) if jobs > 0 else "0"
    access = shlex.quote(testid_access_key())
    secret = shlex.quote(testid_secret_key())
    bucket = shlex.quote(TESTID_BUCKET)
    s3_uid = shlex.quote(TESTID_UID)
    posix_uid = int(TESTID_POSIX_UID)
    return f"""#!/usr/bin/env bash
set -euo pipefail

export REPO_URL={repo}
export BRANCH={branch}
export SRC={src}
export BUILD={build}
export GPFS_ROOT={root}
export NSFS_BASE={nsfs}
export ADOPT_CFG={adopt}
export PORT={port}
export SSL_PORT={ssl_port}
export NINJA_JOBS={jobs_export}
export RGW_USER={user}
export RGW_UID={uid}

if [[ "${{NINJA_JOBS}}" -eq 0 ]]; then
  NINJA_JOBS=$(( $(nproc 2>/dev/null || echo 2) / 2 ))
  if [[ "$NINJA_JOBS" -lt 1 ]]; then
    NINJA_JOBS=1
  fi
  echo "NINJA_JOBS auto = $NINJA_JOBS (max(1, nproc/2))"
  export NINJA_JOBS
fi

need_pkgs=()
command -v git >/dev/null || need_pkgs+=(git)
command -v cmake >/dev/null || need_pkgs+=(cmake)
command -v ninja >/dev/null || need_pkgs+=(ninja-build)
command -v setcap >/dev/null || need_pkgs+=(libcap)
command -v openssl >/dev/null || need_pkgs+=(openssl)
rpm -q liburing-devel &>/dev/null || need_pkgs+=(liburing-devel)
if ((${{#need_pkgs[@]}})); then
  echo "Installing ZGW build packages: ${{need_pkgs[*]}}"
  dnf install -y "${{need_pkgs[@]}}"
fi
for tool in git cmake ninja setcap openssl; do
  command -v "$tool" >/dev/null || {{
    echo "ERROR: required tool missing after package install: $tool" >&2
    exit 1
  }}
done

# NSFS impersonation needs io_uring. Some lab images ship with it fully disabled (2).
if [[ -r /proc/sys/kernel/io_uring_disabled ]]; then
  cur=$(cat /proc/sys/kernel/io_uring_disabled 2>/dev/null || echo "")
  if [[ "$cur" != "0" ]]; then
    echo "Enabling kernel.io_uring_disabled=0 (was $cur) for NSFS impersonation"
    sysctl -w kernel.io_uring_disabled=0 >/dev/null
    mkdir -p /etc/sysctl.d
    echo 'kernel.io_uring_disabled = 0' >/etc/sysctl.d/99-zgw-io-uring.conf
  fi
fi

# Refuse a busy listen port before the long source build (stale daemon / other service).
if ss -ltnH "sport = :$PORT" 2>/dev/null | grep -q .; then
  echo "ERROR: TCP port $PORT is already in use — free it before ZGW bring-up" >&2
  ss -ltnH "sport = :$PORT" || true
  exit 1
fi
if ss -ltnH "sport = :$SSL_PORT" 2>/dev/null | grep -q .; then
  echo "ERROR: TCP ssl_port $SSL_PORT is already in use — free it before ZGW bring-up" >&2
  ss -ltnH "sport = :$SSL_PORT" || true
  exit 1
fi

# Resume mid-ninja builds (have build.ninja). Wipe failed cmake (no ninja file).
if [[ -d $BUILD && ! -x $BUILD/bin/radosgw && ! -f $BUILD/build.ninja ]]; then
  echo "Removing incomplete cmake configure: $BUILD"
  rm -rf "$BUILD"
fi

# C++23 rgw compile OOMs on small nodes (≈8GiB, no swap) at high -j.
if ! swapon --show | grep -q .; then
  SWAPFILE=/root/ceph-nsfs-swapfile
  if [[ ! -f $SWAPFILE ]]; then
    echo "Creating 4G swap at $SWAPFILE (no swap configured)"
    fallocate -l 4G "$SWAPFILE" || dd if=/dev/zero of="$SWAPFILE" bs=1M count=4096
    chmod 600 "$SWAPFILE"
    mkswap "$SWAPFILE"
  fi
  swapon "$SWAPFILE" || true
fi
swapon --show || true
free -h || true

if [[ ! -d $SRC/.git ]]; then
  git clone --branch "$BRANCH" --single-branch "$REPO_URL" "$SRC"
fi
cd "$SRC"
git fetch origin "$BRANCH"
git checkout "$BRANCH"
git pull --ff-only origin "$BRANCH"
# Skip arrow / breakpad / lss: not required for RGW NSFS. Sticky update=none so
# install-deps.sh (which re-runs submodule update) cannot re-fetch them.
git checkout HEAD -- .gitmodules 2>/dev/null || true
git config submodule.src/arrow.update none
git config submodule.src/breakpad.update none
git config submodule.src/lss.update none
git config -f .gitmodules submodule.src/arrow.update none
git config -f .gitmodules submodule.src/breakpad.update none
git config -f .gitmodules submodule.src/lss.update none
rm -rf "$SRC/src/arrow" "$SRC/src/breakpad" "$SRC/src/lss"
git submodule update --init --recursive --recommend-shallow
# --recommend-shallow can leave empty working trees (only .git). Force-checkout
# those so cmake finds sources (e.g. src/isa-l/crc/*.asm). Skip intentional empties.
git submodule foreach '
  case "$sm_path" in
    src/arrow|src/breakpad|src/lss) exit 0 ;;
  esac
  if [[ -z "$(ls -A . 2>/dev/null | grep -v "^\\.git$")" ]]; then
    echo "Re-checking out empty submodule $sm_path"
    cd "$toplevel" && git submodule update --init --force -- "$sm_path"
  fi
'
git log -1 --oneline

if [[ -x ./install-deps.sh ]]; then
  FOR_MAKE_CHECK=false ./install-deps.sh
fi

if [[ ! -d $BUILD ]]; then
  cd "$SRC"
  ./do_cmake.sh \\
    -DCMAKE_BUILD_TYPE=RelWithDebInfo \\
    -DWITH_RADOSGW=ON \\
    -DWITH_RADOSGW_NSFS=ON \\
    -DWITH_RADOSGW_POSIX=ON \\
    -DWITH_RADOSGW_DBSTORE=ON \\
    -DWITH_RADOSGW_STANDALONE=ON \\
    -DWITH_LIBURING=ON \\
    -DWITH_SYSTEM_LIBURING=ON \\
    -DWITH_BREAKPAD=OFF \\
    -DWITH_MGR=OFF \\
    -DWITH_MGR_DASHBOARD_FRONTEND=OFF \\
    -DWITH_MANPAGE=OFF \\
    -DWITH_RADOSGW_AMQP_ENDPOINT=OFF \\
    -DWITH_RADOSGW_KAFKA_ENDPOINT=OFF \\
    -DWITH_RADOSGW_LANCEDB=OFF \\
    -DWITH_RADOSGW_SELECT_PARQUET=OFF \\
    -DWITH_TESTS=OFF
fi

cd "$BUILD"
# vstart needs ceph-conf (+ radosgw-admin); radosgw alone is not enough.
echo "ninja -j$NINJA_JOBS bin/radosgw bin/radosgw-admin bin/ceph-conf (resume ok)"
ninja -j"$NINJA_JOBS" bin/radosgw bin/radosgw-admin bin/ceph-conf
./bin/radosgw --version
test -x ./bin/ceph-conf
test -x ./bin/radosgw-admin

# --- 4. prep ---
mkdir -p "$NSFS_BASE" "$BUILD/dev/rgw/nsfs/"{{userdb,lmdb}} "$BUILD/out" "$BUILD/asok"
id "$RGW_USER" &>/dev/null || useradd -r -u "$RGW_UID" -U -s /sbin/nologin -d /home/"$RGW_USER" "$RGW_USER"
chown -R root:"$RGW_USER" "$GPFS_ROOT"
chmod 775 "$GPFS_ROOT" "$NSFS_BASE" || true
# LMDB/userdb/out must be writable by rgwnsfs (BucketCache remove_all aborts otherwise).
chown -R "$RGW_USER:$RGW_USER" \\
  "$BUILD/dev/rgw/nsfs" "$BUILD/out" "$BUILD/asok"
chmod -R u+rwX "$BUILD/dev/rgw/nsfs" "$BUILD/out" "$BUILD/asok"
setcap 'cap_dac_read_search,cap_setuid,cap_setgid,cap_dac_override,cap_chown,cap_fowner+p' \\
  "$BUILD/bin/radosgw"
getcap "$BUILD/bin/radosgw"
# runuser as rgwnsfs must traverse to $BUILD (often under /root = 0700 → exit 126).
d="$BUILD"
while [[ -n "$d" && "$d" != / ]]; do
  chmod a+rx "$d" 2>/dev/null || true
  d=$(dirname "$d")
done

pkill -f "$BUILD/bin/radosgw" 2>/dev/null || true
fuser -k "${{PORT}}/tcp" 2>/dev/null || true
fuser -k "${{SSL_PORT}}/tcp" 2>/dev/null || true
sleep 1
if ss -ltnH "sport = :$PORT" 2>/dev/null | grep -q .; then
  echo "ERROR: TCP port $PORT still in use after cleanup — aborting bind" >&2
  ss -ltnH "sport = :$PORT" || true
  exit 1
fi

cd "$BUILD"
VARGS=(--store nsfs --port "$PORT" --gpfs --gpfs-root "$GPFS_ROOT" --adoption-mode automatic)
if [[ -n "${{ADOPT_CFG}}" && -d $ADOPT_CFG ]]; then
  VARGS+=(--noobaa-config-root "$ADOPT_CFG")
fi
../src/script/rgw/rgw-vstart.sh "${{VARGS[@]}}"

pkill -f "$BUILD/bin/radosgw" 2>/dev/null || true
fuser -k "${{PORT}}/tcp" 2>/dev/null || true
fuser -k "${{SSL_PORT}}/tcp" 2>/dev/null || true
sleep 1
if ss -ltnH "sport = :$PORT" 2>/dev/null | grep -q .; then
  echo "ERROR: TCP port $PORT still in use after vstart stop — aborting bind" >&2
  exit 1
fi

CONF=$BUILD/ceph.conf
grep -q rgw_nsfs_impersonate "$CONF" || \\
  sed -i '/rgw backend store = nsfs/a\\        rgw_nsfs_impersonate = true' "$CONF"
grep -q rgw_nsfs_listing_revalidate "$CONF" || \\
  sed -i '/rgw backend store = nsfs/a\\        rgw_nsfs_listing_revalidate = true' "$CONF"
grep -q rgw_nsfs_dynamic_supplemental_groups "$CONF" || \\
  sed -i '/rgw backend store = nsfs/a\\        rgw_nsfs_dynamic_supplemental_groups = true' "$CONF"

# Lab self-signed TLS for beast ssl_port (HTTPS put/get parity with CES :6443).
# Cert paths must be readable by $RGW_USER — $BUILD often lives under /root (0700),
# so materialize copies under /tmp for the frontend.
CRT=/tmp/zgw-lab.crt
KEY=/tmp/zgw-lab.key
if [[ ! -f $CRT || ! -f $KEY ]]; then
  echo "Generating lab self-signed cert $CRT"
  openssl req -x509 -nodes -newkey rsa:2048 \\
    -keyout "$KEY" -out "$CRT" -days 3650 \\
    -subj "/CN=zgw-lab"
fi
chmod a+r "$CRT" "$KEY"
# Keep copies next to the build tree for operators inspecting the node.
cp -f "$CRT" "$KEY" "$BUILD/" 2>/dev/null || true

# conf + libs must also be readable by rgwnsfs; keep nsfs dirs owned by rgwnsfs.
chmod a+r "$CONF" 2>/dev/null || true
chmod -R a+rX "$BUILD/lib" 2>/dev/null || true
chown -R "$RGW_USER:$RGW_USER" \\
  "$BUILD/dev/rgw/nsfs" "$BUILD/out" "$BUILD/asok"
# wipe stale LMDB cache that may be root-owned from a prior root vstart
rm -rf "$BUILD/dev/rgw/nsfs/lmdb"/*
mkdir -p "$BUILD/dev/rgw/nsfs/lmdb"
chown -R "$RGW_USER:$RGW_USER" "$BUILD/dev/rgw/nsfs/lmdb"

FRONTEND="beast port=$PORT ssl_port=$SSL_PORT ssl_certificate=$CRT ssl_private_key=$KEY"
# Impersonation threads allocate io_uring rings against RLIMIT_MEMLOCK.
ulimit -l unlimited 2>/dev/null || true
runuser -u "$RGW_USER" -- bash -lc "ulimit -l unlimited 2>/dev/null || true; \\
  export LD_LIBRARY_PATH=$BUILD/lib; \\
  exec \\"$BUILD/bin/radosgw\\" \\
    -c \\"$CONF\\" \\
    -n client.rgw.$PORT \\
    --rgw_frontends=\\"$FRONTEND\\" \\
    --log-file=/tmp/rgw-nsfs-$PORT.log \\
    --admin-socket=/tmp/rgw-nsfs-$PORT.asok \\
    --pid-file=/tmp/rgw-nsfs-$PORT.pid \\
    --rgw_nsfs_impersonate=true \\
    --rgw_nsfs_listing_revalidate=true \\
    --rgw_nsfs_inotify=false \\
    --rgw_nsfs_dynamic_supplemental_groups=true \\
    --debug-rgw=10 --debug-ms=0"

sleep 2
pgrep -a radosgw || true
ss -ltnH "sport = :$PORT" || true
ss -ltnH "sport = :$SSL_PORT" || true
./bin/radosgw --version
code=$(curl -s -o /dev/null -w "%{{http_code}}" "http://127.0.0.1:$PORT/" || true)
echo "HTTP $code"
ssl_code=$(curl -sk -o /dev/null -w "%{{http_code}}" "https://127.0.0.1:$SSL_PORT/" || true)
echo "HTTPS $ssl_code"
if ! ss -ltnH "sport = :$PORT" | grep -q .; then
  echo "ERROR: radosgw not listening on :$PORT — see /tmp/rgw-nsfs-$PORT.log" >&2
  exit 1
fi
if ! ss -ltnH "sport = :$SSL_PORT" | grep -q .; then
  echo "ERROR: radosgw not listening on ssl_port :$SSL_PORT — see /tmp/rgw-nsfs-$PORT.log" >&2
  exit 1
fi

# Bind POSIX identity for vstart user testid (required for CreateBucket under impersonation).
# Keys from library.zgw.testid_defaults (public Ceph lab fixture).
getent group rgwfix >/dev/null || groupadd -g 70010 rgwfix
getent passwd rgwalice >/dev/null || \\
  useradd -u {posix_uid} -M -N -s /sbin/nologin -G rgwfix rgwalice
FIX="$SRC/src/script/rgw/nsfs-impersonate-fixture.py"
if [[ -f $FIX ]]; then
  echo "Binding {TESTID_UID} → uid {posix_uid} via nsfs-impersonate-fixture.py"
  python3 "$FIX" \\
    127.0.0.1 "$PORT" \\
    {access} \\
    {secret} \\
    {bucket} \\
    {s3_uid} {posix_uid}
  ./bin/radosgw-admin -c "$CONF" user info --uid={s3_uid} 2>/dev/null | head || true
  ./bin/radosgw-admin -c "$CONF" bucket list 2>/dev/null || true
else
  echo "ERROR: $FIX missing — CreateBucket will AccessDenied without identity bind" >&2
  exit 1
fi

echo "OK — ZGW daemon up on :$PORT (HTTP) and :$SSL_PORT (HTTPS)  log=/tmp/rgw-nsfs-$PORT.log host=$(hostname)"
"""
