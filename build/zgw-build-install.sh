#!/usr/bin/env bash
# Linear copy-paste: clone → build → daemon up (lab defaults).
# Prefer /root/bringup-rgw-nsfs.sh for restartable steps.
# Docs (preferred branch/paths for labs): docs/zgw-rgw-nsfs-install.md
# This file’s REPO_URL/BRANCH/GPFS_ROOT remain legacy; prefer doc exports.
set -euo pipefail

export REPO_URL=https://github.com/linuxbox2/ceph.git
export BRANCH=wip-nsfs-round2
export SRC=/root/ceph-nsfs
export BUILD=$SRC/build
export GPFS_ROOT=/ibm/fs1/rgw-nsfs
export NSFS_BASE=$GPFS_ROOT/root
export ADOPT_CFG=/ibm/fs1/rgw-nsfs-adopt-cfg   # optional; must exist for adoption
export PORT=8000
export NINJA_JOBS=2

# --- 1. clone ---
if [[ ! -d $SRC/.git ]]; then
  git clone --branch "$BRANCH" --single-branch "$REPO_URL" "$SRC"
fi
cd "$SRC"
git fetch origin "$BRANCH"
git checkout "$BRANCH"
git pull --ff-only origin "$BRANCH"
git submodule update --init --recursive --recommend-shallow
git log -1 --oneline

# --- 2. cmake (first time only) ---
if [[ ! -d $BUILD ]]; then
  cd "$SRC"
  ./do_cmake.sh \
    -DCMAKE_BUILD_TYPE=RelWithDebInfo \
    -DWITH_RADOSGW=ON \
    -DWITH_RADOSGW_NSFS=ON \
    -DWITH_RADOSGW_POSIX=ON \
    -DWITH_RADOSGW_DBSTORE=ON \
    -DWITH_RADOSGW_STANDALONE=ON \
    -DWITH_LIBURING=ON \
    -DWITH_SYSTEM_LIBURING=ON \
    -DWITH_RADOSGW_AMQP_ENDPOINT=OFF \
    -DWITH_RADOSGW_KAFKA_ENDPOINT=OFF \
    -DWITH_TESTS=OFF
fi

# --- 3. build ---
cd "$BUILD"
ninja -j"$NINJA_JOBS" bin/radosgw
./bin/radosgw --version

# --- 4. prep ---
mkdir -p "$NSFS_BASE" "$BUILD/dev/rgw/nsfs/"{userdb,lmdb} "$BUILD/out" "$BUILD/asok"
id rgwnsfs &>/dev/null || useradd -r -u 71000 -U -s /sbin/nologin -d /home/rgwnsfs rgwnsfs
chown -R root:rgwnsfs "$GPFS_ROOT"
chmod 775 "$GPFS_ROOT" "$NSFS_BASE" || true
setcap 'cap_dac_read_search,cap_setuid,cap_setgid,cap_dac_override,cap_chown,cap_fowner+p' \
  "$BUILD/bin/radosgw"
getcap "$BUILD/bin/radosgw"

# --- 5. vstart (writes ceph.conf, bootstraps, starts briefly) ---
pkill -f "$BUILD/bin/radosgw" 2>/dev/null || true
fuser -k ${PORT}/tcp 2>/dev/null || true
cd "$BUILD"
VARGS=(--store nsfs --port "$PORT" --gpfs --gpfs-root "$GPFS_ROOT" --adoption-mode automatic)
[[ -d $ADOPT_CFG ]] && VARGS+=(--noobaa-config-root "$ADOPT_CFG")
# listing revalidate is default true in current branch — do NOT require --with-inotify
../src/script/rgw/rgw-vstart.sh "${VARGS[@]}"

# --- 6. re-exec as rgwnsfs with impersonation (lab pattern) ---
pkill -f "$BUILD/bin/radosgw" 2>/dev/null || true
fuser -k ${PORT}/tcp 2>/dev/null || true
sleep 1

CONF=$BUILD/ceph.conf
grep -q rgw_nsfs_impersonate "$CONF" || \
  sed -i '/rgw backend store = nsfs/a\        rgw_nsfs_impersonate = true' "$CONF"
grep -q rgw_nsfs_listing_revalidate "$CONF" || \
  sed -i '/rgw backend store = nsfs/a\        rgw_nsfs_listing_revalidate = true' "$CONF"
grep -q rgw_nsfs_dynamic_supplemental_groups "$CONF" || \
  sed -i '/rgw backend store = nsfs/a\        rgw_nsfs_dynamic_supplemental_groups = true' "$CONF"

runuser -u rgwnsfs -- env LD_LIBRARY_PATH="$BUILD/lib" \
  "$BUILD/bin/radosgw" \
    -c "$CONF" \
    -n client.rgw.$PORT \
    --rgw_frontends="beast port=$PORT" \
    --log-file=/tmp/rgw-nsfs-$PORT.log \
    --admin-socket=/tmp/rgw-nsfs-$PORT.asok \
    --pid-file=/tmp/rgw-nsfs-$PORT.pid \
    --rgw_nsfs_impersonate=true \
    --rgw_nsfs_listing_revalidate=true \
    --rgw_nsfs_inotify=false \
    --rgw_nsfs_dynamic_supplemental_groups=true \
    --debug-rgw=10 --debug-ms=0

sleep 2
pgrep -a radosgw
ss -ltnH "sport = :$PORT"
./bin/radosgw --version
curl -s -o /dev/null -w "HTTP %{http_code}\n" http://127.0.0.1:$PORT/ || true
echo "OK — daemon up on :$PORT  log=/tmp/rgw-nsfs-$PORT.log"
