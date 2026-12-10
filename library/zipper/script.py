"""Render the remote zipper bring-up bash script (source-build + daemon)."""

from __future__ import annotations

import shlex

from library.zipper.config import ZipperBringupSpec


def render_bringup_script(spec: ZipperBringupSpec, *, gpfs_root: str) -> str:
    """
    Exact lab flow: clone → cmake (once) → ninja radosgw → prep → vstart →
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
    jobs = int(spec.ninja_jobs)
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
export NINJA_JOBS={jobs}
export RGW_USER={user}
export RGW_UID={uid}

need_pkgs=()
command -v git >/dev/null || need_pkgs+=(git)
command -v cmake >/dev/null || need_pkgs+=(cmake)
command -v ninja >/dev/null || need_pkgs+=(ninja-build)
command -v setcap >/dev/null || need_pkgs+=(libcap)
rpm -q liburing-devel &>/dev/null || need_pkgs+=(liburing-devel)
if ((${{#need_pkgs[@]}})); then
  echo "Installing zipper build packages: ${{need_pkgs[*]}}"
  dnf install -y "${{need_pkgs[@]}}"
fi
for tool in git cmake ninja setcap; do
  command -v "$tool" >/dev/null || {{
    echo "ERROR: required tool missing after package install: $tool" >&2
    exit 1
  }}
done
# Resume incomplete trees (OOM kills mid-ninja). Only wipe a corrupt empty stub.
if [[ -d $BUILD && ! -f $BUILD/CMakeCache.txt && ! -x $BUILD/bin/radosgw ]]; then
  echo "Removing unusable build stub: $BUILD"
  rm -rf "$BUILD"
fi

# C++23 rgw compile OOMs on small GPFS clients (≈8GiB, no swap) at -j2.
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
rm -rf "$SRC/src/arrow"
git -c submodule.src/arrow.update=none submodule update --init --recursive --recommend-shallow
git log -1 --oneline

if [[ -x ./install-deps.sh ]]; then
  ./install-deps.sh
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
cd "$BUILD"
VARGS=(--store nsfs --port "$PORT" --gpfs --gpfs-root "$GPFS_ROOT" --adoption-mode automatic)
if [[ -n "${{ADOPT_CFG}}" && -d $ADOPT_CFG ]]; then
  VARGS+=(--noobaa-config-root "$ADOPT_CFG")
fi
../src/script/rgw/rgw-vstart.sh "${{VARGS[@]}}"

pkill -f "$BUILD/bin/radosgw" 2>/dev/null || true
fuser -k "${{PORT}}/tcp" 2>/dev/null || true
sleep 1

CONF=$BUILD/ceph.conf
grep -q rgw_nsfs_impersonate "$CONF" || \\
  sed -i '/rgw backend store = nsfs/a\\        rgw_nsfs_impersonate = true' "$CONF"
grep -q rgw_nsfs_listing_revalidate "$CONF" || \\
  sed -i '/rgw backend store = nsfs/a\\        rgw_nsfs_listing_revalidate = true' "$CONF"
grep -q rgw_nsfs_dynamic_supplemental_groups "$CONF" || \\
  sed -i '/rgw backend store = nsfs/a\\        rgw_nsfs_dynamic_supplemental_groups = true' "$CONF"

# conf + libs must also be readable by rgwnsfs; keep nsfs dirs owned by rgwnsfs.
chmod a+r "$CONF" 2>/dev/null || true
chmod -R a+rX "$BUILD/lib" 2>/dev/null || true
chown -R "$RGW_USER:$RGW_USER" \\
  "$BUILD/dev/rgw/nsfs" "$BUILD/out" "$BUILD/asok"
# wipe stale LMDB cache that may be root-owned from a prior root vstart
rm -rf "$BUILD/dev/rgw/nsfs/lmdb"/*
mkdir -p "$BUILD/dev/rgw/nsfs/lmdb"
chown -R "$RGW_USER:$RGW_USER" "$BUILD/dev/rgw/nsfs/lmdb"

runuser -u "$RGW_USER" -- env LD_LIBRARY_PATH="$BUILD/lib" \\
  "$BUILD/bin/radosgw" \\
    -c "$CONF" \\
    -n client.rgw.$PORT \\
    --rgw_frontends="beast port=$PORT" \\
    --log-file=/tmp/rgw-nsfs-$PORT.log \\
    --admin-socket=/tmp/rgw-nsfs-$PORT.asok \\
    --pid-file=/tmp/rgw-nsfs-$PORT.pid \\
    --rgw_nsfs_impersonate=true \\
    --rgw_nsfs_listing_revalidate=true \\
    --rgw_nsfs_inotify=false \\
    --rgw_nsfs_dynamic_supplemental_groups=true \\
    --debug-rgw=10 --debug-ms=0

sleep 2
pgrep -a radosgw || true
ss -ltnH "sport = :$PORT" || true
./bin/radosgw --version
code=$(curl -s -o /dev/null -w "%{{http_code}}" "http://127.0.0.1:$PORT/" || true)
echo "HTTP $code"
if ! ss -ltnH "sport = :$PORT" | grep -q .; then
  echo "ERROR: radosgw not listening on :$PORT — see /tmp/rgw-nsfs-$PORT.log" >&2
  exit 1
fi
echo "OK — zipper daemon up on :$PORT  log=/tmp/rgw-nsfs-$PORT.log host=$(hostname)"
"""
