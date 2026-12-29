# ZGW / RGW NSFS — manual build and bring-up

This installs **Ceph RADOS Gateway with the NSFS backend** (lab nickname **ZGW** / **RGW NSFS**): a standalone `radosgw` that stores S3 objects as files on GPFS/Scale. Long term it is intended as the **Scale S3 stack in place of NooBaa**. Today’s helper script is still a **lab vstart bring-up**, not a drop-in `mms3` / `mmces` replacement.

**Script (legacy defaults left unchanged):** [`build/zgw-build-install.sh`](../build/zgw-build-install.sh)
**Prefer on lab hosts if present:** `/root/bringup-rgw-nsfs.sh` (restartable steps)
This page documents **where to run**, **which git branch to use**, **how to pick values from your cluster**, then the same bring-up steps as the script (with recommended overrides).

CES NooBaa (current product path in this repo): [ces-protocols.md](ces-protocols.md).

---

## Source tree (prefer upstream `rgw-standalone`)

[ceph/ceph#73884](https://github.com/ceph/ceph/pull/73884) (**Wip rgw standalone nsfs**) merged into branch `**rgw-standalone`** on `**ceph/ceph**` (merge commit `dcef48c2…`, 2026-11-30). It supersedes the older “nsfs round2” line ([#72313](https://github.com/ceph/ceph/pull/72313)).

| Preference                   | Repo                                    | Branch               | Notes                                                                                                            |
| ---------------------------- | --------------------------------------- | -------------------- | ---------------------------------------------------------------------------------------------------------------- |
| **Recommended (new builds)** | `https://github.com/ceph/ceph.git`      | `**rgw-standalone`** | Contains #73884 NSFS standalone work                                                                             |
| Script default (legacy)      | `https://github.com/linuxbox2/ceph.git` | `wip-nsfs-round2`    | Still what [`zgw-build-install.sh`](../build/zgw-build-install.sh) exports; do not treat as current for new labs |

```bash
# Recommended exports for clone/build (override the script’s REPO_URL/BRANCH)
export REPO_URL=https://github.com/ceph/ceph.git
export BRANCH=rgw-standalone
```

Notable from #73884 for operators: many `rgw_nsfs_*` options (impersonate, listing revalidate, dynamic supplemental groups, adoption / `rgw_nsfs_noobaa_config_root`, GPFS LWE locking, batch xattrs). `rgw_nsfs_base_path` is a fallback owner `new_buckets_path`, **not** a global “all buckets live under this directory” root. The branch is `**rgw-standalone`**, not `main`.

---

## Recommendation: use protocol (CES) nodes

If ZGW replaces NooBaa as Scale’s S3 protocol service, install and run it on the **same class of nodes NooBaa uses today — protocol / CES nodes** (`p1`, `p2`, …).

| Node class | Why |
|------------|-----|
| **Protocol / CES (`p`*)** | Correct product shape: S3 terminates where Scale puts protocol services (S3/NFS/SMB), GPFS is mounted, CES export IPs are pinned here |
| Admin (`n4`) / NSD (`n1`–`n3`) | Can build/run for experiments, but that is **not** where customers expect the S3 protocol |
| Protocol client (`client-*`, `access: protocol`) | **Client only** — drive `aws`/boto3 against ZGW; do **not** install the gateway here |
| GPFS client (`access: gpfs`) | Useful for POSIX checks of NSFS files; not the S3 front-end |

**Lab caveat:** `zgw-build-install.sh` starts a standalone `radosgw` on `**$PORT` (default `8000`)**. It does **not** register with `mmces` / `mms3`. On a cluster that already has NooBaa:

- NooBaa keeps **CES IPs `:6001` / `:6443`** (`mms3 config list`)
- ZGW lab daemon listens on **protocol node IP `:8000`**
- They can coexist for side-by-side tests; replacing NooBaa for real means a later CES integration (out of scope of this script)

---

## How to pick host and paths (with `scale-ces-s3-1` example)

### 1. Find protocol nodes and CES IPs

**From zypper inventory** (Jenkins / laptop that owns the env):

```bash
# Example path from your workspace
cat work/context/scale-ces-s3-1/run.yaml
```

| Field in `run.yaml` | Example (`scale-ces-s3-1`) | Use for |
|---------------------|----------------------------|---------|
| `nodes` with names `…-p1`, `…-p2` | `p1` → `10.243.104.123`, `p2` → `10.243.104.124` | **SSH target to install ZGW** |
| `ces_addresses` | `10.243.104.127`, `10.243.104.128` | Current **NooBaa** client endpoints (`:6001`) |
| `filesystem_mount` | `/ibm/scale_volume` | Confirms Scale FS mount on protocol nodes |
| `clients` (`access: protocol`) | `client-1-0` → `10.243.104.125` | Optional S3 API client after ZGW is up |
| `scale_clients` (`access: gpfs`) | `gpfs-client-1-0` → `10.243.104.126` | Optional FS inspection of NSFS files |
| `s3:` (NooBaa) | account `zypper-s3`, path `/ibm/scale_volume/s3` | **Current** CES S3 — not what the ZGW script configures |

**From Scale (on any Scale node, e.g. admin `n4`):**

```bash
/usr/lpp/mmfs/6.0.1.2/ansible-toolkit/spectrumscale node list
# Look for: [Protocols] S3 Enabled; Protocol Node column = p1/p2
# Look for: [Export IP address] = CES pool (NooBaa front-end today)
```

**Example pick for this cluster:** install ZGW on `**p1` (`10.243.104.123`)**, optionally also `**p2` (`10.243.104.124`)** later for HA experiments.

```bash
ssh root@10.243.104.123
# Confirm you are on a CES/protocol node and GPFS is mounted
/usr/lpp/mmfs/bin/mmces service list    # expect S3 running (NooBaa today)
df -h /ibm/scale_volume
```

### 2. Script defaults vs what to use on this lab

[`zgw-build-install.sh`](../build/zgw-build-install.sh) still ships these values (left unchanged on purpose):

| Variable | Script value (legacy) | Meaning |
|----------|----------------------|---------|
| `REPO_URL` / `BRANCH` | `linuxbox2/ceph` / `wip-nsfs-round2` | **Prefer** `ceph/ceph` / `rgw-standalone` instead (see above) |
| `SRC` / `BUILD` | `/root/ceph-nsfs`, `…/build` | Build tree on the **protocol node** |
| `GPFS_ROOT` | `/ibm/fs1/rgw-nsfs` | NSFS GPFS root in the script |
| `NSFS_BASE` | `/ibm/fs1/rgw-nsfs/root` | Object data under root |
| `ADOPT_CFG` | `/ibm/fs1/rgw-nsfs-adopt-cfg` | Script placeholder only — must be a **real** NooBaa config tree if used; see [Adoption](#adoption-optional-noobaa--zgw) |
| `PORT` | `8000` | ZGW listen port on the protocol node |
| `NINJA_JOBS` | `2` | Parallel compile jobs |

`**scale-ces-s3-1` filesystem (confirmed):** GPFS is only:

```text
scale_volume on /ibm/scale_volume type gpfs (rw,relatime,seclabel)
```

There is **no** `/ibm/fs1`. NooBaa data stays under `**/ibm/scale_volume/s3`**. For ZGW on this cluster, override paths when running the manual steps (do not edit the committed script unless you choose to later):

| Variable | Use on `scale-ces-s3-1` |
|----------|-------------------------|
| `GPFS_ROOT` | `/ibm/scale_volume/rgw-nsfs` |
| `NSFS_BASE` | `/ibm/scale_volume/rgw-nsfs/root` |
| `ADOPT_CFG` | `/ibm/scale_volume/ces/s3-config` when adopting (see [Adoption](#adoption-optional-noobaa--zgw)). Leave unset for greenfield. Do **not** `mkdir` a fake adopt path. |

Do **not** set `GPFS_ROOT` to `/ibm/scale_volume/s3` while NooBaa is live.

### 3. What NooBaa shows today (contrast only)

On `p1` you already have:

```text
mms3 account list  →  zypper-s3 → /ibm/scale_volume/s3 (9101:9101)
mms3 bucket list   →  zypper-test → /ibm/scale_volume/s3/zypper-test
mms3 config list   →  ENDPOINT_PORT 6001, ENDPOINT_SSL_PORT 6443, ALLOW_HTTP true
```

That is the **current** CES S3 stack. ZGW is a **second** daemon on `**:8000`** writing under your chosen `**$GPFS_ROOT**` (on this lab: `/ibm/scale_volume/rgw-nsfs`), until product integration replaces NooBaa behind CES ports.

---

## What bring-up produces

| Item | Value |
|------|--------|
| Binary | `/root/ceph-nsfs/build/bin/radosgw` |
| Config | `/root/ceph-nsfs/build/ceph.conf` |
| Endpoint (lab) | `http://<protocol-node-ip>:8000` e.g. `http://10.243.104.123:8000` |
| Runtime user | `rgwnsfs` (uid `71000`) |
| Log / pid / asok | `/tmp/rgw-nsfs-8000.log`, `.pid`, `.asok` |
| Objects (this lab) | `/ibm/scale_volume/rgw-nsfs/root/...` |

The linear script still embeds legacy `REPO_URL`/`BRANCH`/`GPFS_ROOT`. Prefer the **manual steps below** with the recommended exports, or copy the script and adjust those three variables locally before running.

---

## Prerequisites (on the protocol node)

Run as **root** on a protocol/CES node (example: `p1` `10.243.104.123`). Complete the **compile/build** block before Step 1.

### Host / cluster

| Need | Check | Example (`scale-ces-s3-1`) |
|------|--------|----------------------------|
| Protocol node | `spectrumscale node list` / `run.yaml` `…-p1` | `ssh root@10.243.104.123` |
| GPFS mounted | `df -hT \| grep gpfs` | `scale_volume` on `/ibm/scale_volume` |
| ZGW data dir parent | writable on GPFS | create `/ibm/scale_volume/rgw-nsfs` later in Step 4 |
| Port `8000` free | `ss -ltnH 'sport = :8000'` | empty (NooBaa uses `:6001`) |
| GitHub reachability | `curl -sI https://github.com` | needed to clone `ceph/ceph` |

### Compile and build (required)

Flow: **deps → `do_cmake.sh` (configure only) → `ninja` (compile)**. CMake does not build `bin/radosgw` by itself.

Seen on `scale-ces-s3-1` `p1` (RHEL 9.8): configure failed with `Could not find SPHINX_BUILD` until man pages were disabled or Sphinx installed. Use the lean flags below to avoid the next common traps (LanceDB/`cargo`, dashboard `npm`).

#### 1. RHEL subscription / repos

Protocol images often lack repos until subscribed. Enable BaseOS, AppStream, and CodeReady Builder (matches lab `configs/os/rhel-9.yaml`). `install-deps.sh` on RHEL also expects **EPEL** and `dnf-utils` (it installs them when it can):

```bash
subscription-manager status
# register/attach if needed, then:
subscription-manager repos --enable=rhel-9-for-x86_64-baseos-rpms
subscription-manager repos --enable=rhel-9-for-x86_64-appstream-rpms
subscription-manager repos --enable=codeready-builder-for-rhel-9-x86_64-rpms
dnf install -y dnf-utils
dnf -y install --nogpgcheck https://dl.fedoraproject.org/pub/epel/epel-release-latest-9.noarch.rpm || true
dnf clean all && dnf makecache
```

#### 2. Bootstrap tools (before full `install-deps`)

```bash
dnf install -y \
  git cmake cmake3 ninja-build gcc-c++ make python3 python3-devel \
  libcap libcap-devel \
  liburing liburing-devel \
  pkgconf-pkg-config \
  libxml2-devel expat-devel openssl-devel libcurl-devel \
  liboath-devel
# Optional if you keep WITH_MANPAGE=ON (default upstream):
# dnf install -y python3-sphinx
```

| Package / tool | Why |
|----------------|-----|
| `git` | Clone `rgw-standalone` |
| `cmake` / `cmake3` | RHEL often provides `cmake3`; `do_cmake.sh` picks it |
| `ninja-build` | Actual compile after configure |
| `gcc-c++`, `make`, `python3` (≥ 3.9) | Compile + Ceph scripts |
| `liburing(-devel)` | `-DWITH_LIBURING=ON -DWITH_SYSTEM_LIBURING=ON` |
| `libcap(-devel)` | `setcap` for NSFS impersonation |
| `expat-devel`, `liboath-devel` | RGW CMake `find_package(EXPAT/OATH REQUIRED)` |
| `openssl-devel`, `libcurl-devel` | Beast / SSL |
| `python3-sphinx` | Only if you do **not** pass `-DWITH_MANPAGE=OFF` |

#### 3. Full Ceph BuildRequires — run `install-deps.sh` (required)

After clone (Step 1), from the source tree:

```bash
cd /root/ceph-nsfs   # $SRC
# Leaner (skip make-check extras). Default interactive SSH sets FOR_MAKE_CHECK=true.
FOR_MAKE_CHECK=false ./install-deps.sh
```

On RHEL this runs `dnf builddep` against a generated `ceph.spec` (Boost, snappy, lz4, libblkid, udev, OpenLDAP, FUSE, RDMA verbs, gperftools, etc.). **Re-run** after any configure/link failure about missing packages.

Without a successful `install-deps.sh`, expect serial CMake errors for RDMA, FUSE, RBD/`udev`, Babeltrace, Jaeger, Arrow/Parquet, and more — unless you turn those features `OFF` (next section).

#### 4. Recommended CMake flags (lab ZGW on protocol node)

**Enable** (needed for this stack):

| Flag | Why |
|------|-----|
| `-DWITH_RADOSGW=ON` | RGW |
| `-DWITH_RADOSGW_NSFS=ON` | NSFS |
| `-DWITH_RADOSGW_POSIX=ON` | POSIX / standalone dependency |
| `-DWITH_RADOSGW_DBSTORE=ON` | DBStore (NSFS depends on it) |
| `-DWITH_RADOSGW_STANDALONE=ON` | Standalone / vstart-style gateway |
| `-DWITH_LIBURING=ON` `-DWITH_SYSTEM_LIBURING=ON` | System liburing |
| `-DWITH_RADOSGW_AMQP_ENDPOINT=OFF` `-DWITH_RADOSGW_KAFKA_ENDPOINT=OFF` | Fewer deps (as in the script) |
| `-DWITH_TESTS=OFF` | Skip test binaries |

**Also set for a lean lab configure** (avoids failures seen upstream / on this host; not all are in `zgw-build-install.sh`):

| Flag                                    | Avoids                                         |
| --------------------------------------- | ---------------------------------------------- |
| `**-DWITH_MANPAGE=OFF**`                | `Could not find SPHINX_BUILD` (hit on `p1`)    |
| `**-DWITH_RADOSGW_LANCEDB=OFF**`        | Requires **cargo ≥ 1.91** on x86_64 by default |
| `**-DWITH_MGR_DASHBOARD_FRONTEND=OFF**` | Needs `npm` / Node for dashboard UI            |
| `-DWITH_BABELTRACE=OFF`                 | Optional if Babeltrace packages missing        |
| `-DWITH_JAEGER=OFF`                     | Optional if Jaeger deps missing                |

Ceph’s own quick guide uses similar “turn off what you do not need” flags for component builds.

`do_cmake.sh` note: if `build/` already exists it **exits without reconfiguring**. After a failed configure:

```bash
rm -rf /root/ceph-nsfs/build
# then re-run ./do_cmake.sh with the full flag set
```

#### 5. Disk, CPU, memory

| Resource | Guidance |
|----------|----------|
| Free disk under `/root` (or `$SRC`) | Debug/RelWithDebInfo trees are large — plan **≥ 40–60 GiB** free |
| `NINJA_JOBS` | `ninja -j"$NINJA_JOBS"`. On `p1` with **8 CPUs / ~32 GiB RAM**, `6` (or `8`) is fine; use `2` if OOM |
| Time | First `bin/radosgw` build is long on protocol VMs |

```bash
nproc; free -h; df -h /root
export NINJA_JOBS=6    # example for scale-ces-s3-1 p1
```

#### 6. Runtime / GPFS (needed to *run*, not only compile)

| Need | Notes |
|------|--------|
| GPFS on node | Protocol nodes; `--gpfs` vstart needs the FS |
| `setcap` | Re-apply after every rebuild of `bin/radosgw` |
| User `rgwnsfs` | Created in Step 4 if missing (uid `71000`) |

#### 7. Quick validation before a full build

```bash
command -v git cmake cmake3 ninja g++ python3
python3 -c 'import sys; assert sys.version_info >= (3,9), sys.version'
rpm -q liburing-devel libcap-devel expat-devel liboath-devel openssl-devel || true
command -v sphinx-build || echo "no sphinx — use -DWITH_MANPAGE=OFF"
command -v cargo || echo "no cargo — use -DWITH_RADOSGW_LANCEDB=OFF"
df -hT /ibm/scale_volume
ss -ltnH 'sport = :8000' || true
```

**Pass if:** compilers/`ninja` exist; Python ≥ 3.9; `/ibm/scale_volume` is `gpfs`; port `8000` free; then clone → `FOR_MAKE_CHECK=false ./install-deps.sh` → `do_cmake` (with lean flags) → `ninja`.

---

### Recommended exports for `scale-ces-s3-1` on `p1`

```bash
ssh root@10.243.104.123
df -h /ibm/scale_volume    # expect: scale_volume on /ibm/scale_volume type gpfs

export REPO_URL=https://github.com/ceph/ceph.git
export BRANCH=rgw-standalone
export SRC=/root/ceph-nsfs
export BUILD=$SRC/build
export GPFS_ROOT=/ibm/scale_volume/rgw-nsfs
export NSFS_BASE=$GPFS_ROOT/root
# Greenfield: leave ADOPT_CFG unset (vstart skips --noobaa-config-root when unset/missing).
# Adoption needs recorded version >= 5.23.0 in system.json (real NooBaa or lab spoof; no NooBaa restart):
# export ADOPT_CFG=/ibm/scale_volume/ces/s3-config
export PORT=8000
export NINJA_JOBS=6
```

(Script-only legacy: `linuxbox2` / `wip-nsfs-round2` / `/ibm/fs1/rgw-nsfs` — see tables above.)

---

## Adoption (optional) — NooBaa → ZGW

**Do not create an empty directory** such as `/ibm/scale_volume/rgw-nsfs-adopt-cfg` and pass it as `--noobaa-config-root`. Adoption imports **existing NooBaa account/bucket JSON** (and related config). An empty tree is not a valid adopt source.

### Hard requirement: NooBaa ≥ `5.23.0`

ZGW adoption **succeeds only when the running NooBaa/CES S3 package is `5.23.0` or newer**. Anything older is treated as **not verified** and adoption **does not finish** (even if the config tree is readable).

| NooBaa / recorded version | Adoption |
|--------------------------|----------|
| **≥ `5.23.0`** (real package **or** recorded via lab workaround below) | Allowed (when config root is valid) |
| **&lt; `5.23.0`** with no workaround (e.g. lab `5.21.4`) | **Fails** — greenfield, or apply [lab workaround](#lab-workaround-spoof-5230-in-systemjson-no-noobaa-restart) |

ZGW reads the versions from `$ADOPT_CFG/system.json` (per-host `current_version` and `config_directory.upgrade_package_version`), not only from RPMs. Check before setting `ADOPT_CFG`:

```bash
jq . /ibm/scale_volume/ces/s3-config/system.json
rpm -qa | grep -iE 'noobaa|mms3|s3' | head
mms3 version 2>/dev/null || true
```

| Mode | `ADOPT_CFG` / `--noobaa-config-root` | Object data |
|------|--------------------------------------|------------|
| **Greenfield** (first lab bring-up) | Omit — do not pass the flag | New buckets under NSFS/`GPFS_ROOT` layout |
| **Adoption** | Recorded NooBaa version **≥ 5.23.0** (real or workaround) **and** an **existing** NooBaa config root with accounts/buckets/identities metadata | Bucket records keep their FS paths (e.g. `/ibm/scale_volume/s3/zypper-test`) — data is **not** copied into `rgw-nsfs` |

### Find the real NooBaa / CES S3 config root (on `p1`)

```bash
# CES shared root (often where S3 config lives)
mmlsconfig cesSharedRoot

# Common Scale CES S3 layouts — inspect what exists on *your* cluster:
ls -la "$(mmlsconfig cesSharedRoot 2>/dev/null | awk 'NF{print $NF; exit}')" 2>/dev/null || true
# Examples seen in Scale/NooBaa docs (paths vary by install):
#   <cesSharedRoot>/ces/s3-config/
#   <cesSharedRoot>/noobaa/config/   # often has accounts/ and buckets/
find /ibm/scale_volume -maxdepth 4 -type d \( -name s3-config -o -name accounts -o -name buckets \) 2>/dev/null | head
```

A usable adopt root typically has **account/bucket/identity config** (JSON), not merely an empty folder. On `scale-ces-s3-1` the live tree is:

```text
/ibm/scale_volume/ces/s3-config/identities/…
```

IBM docs also refer to layouts with `accounts/` / `buckets/` under `…/ces/s3-config`. Confirm with:

```bash
# After you identify CANDIDATE_ROOT:
ls -la "${CANDIDATE_ROOT}"
ls -la "${CANDIDATE_ROOT}/identities" 2>/dev/null || true
ls -la "${CANDIDATE_ROOT}/accounts" 2>/dev/null || true
ls -la "${CANDIDATE_ROOT}/buckets" 2>/dev/null || true
```

### Wire adoption into vstart (only when the tree is real)

```bash
# scale-ces-s3-1 example:
export ADOPT_CFG=/ibm/scale_volume/ces/s3-config
test -d "$ADOPT_CFG" || { echo "ADOPT_CFG missing"; exit 1; }

VARGS=(--store nsfs --port "$PORT" --gpfs --gpfs-root "$GPFS_ROOT" --adoption-mode automatic)
VARGS+=(--noobaa-config-root "$ADOPT_CFG")
echo "${VARGS[@]}"
```

Script/doc placeholder `/ibm/…/rgw-nsfs-adopt-cfg` is **legacy naming only**. Prefer the live CES path above.

### Lab example: `scale-ces-s3-1` is NooBaa `5.21.4` (&lt; `5.23.0`)

Without a workaround, pointing at `/ibm/scale_volume/ces/s3-config` makes the driver **read** the tree and may list NooBaa bucket names (e.g. `zypper-test`), but adoption **does not finish**:

```text
ERROR: adoption: … runs NooBaa 5.21.4, which is not verified
ERROR: adoption: … config_directory.upgrade_package_version is 5.21.4, which is not verified
ERROR: adoption did not finish: (95) Operation not supported
```

Typical `system.json` on this lab (before workaround):

```json
{
  "scale-ces-s3-1-scale-1-p1": {
    "current_version": "5.21.4",
    "config_dir_version": "1.0.0",
    "upgrade_history": { "successful_upgrades": [] }
  },
  "config_directory": {
    "config_dir_version": "1.0.0",
    "upgrade_package_version": "5.21.4",
    "phase": "CONFIG_DIR_UNLOCKED",
    "upgrade_history": { "successful_upgrades": [] }
  },
  "scale-ces-s3-1-scale-1-p2": {
    "current_version": "5.21.4",
    "config_dir_version": "1.0.0",
    "upgrade_history": { "successful_upgrades": [] }
  }
}
```

### Lab workaround: spoof `5.23.0` in `system.json` (no NooBaa restart)

**Lab only.** This does **not** upgrade NooBaa packages. It only changes the versions ZGW’s adoption gate reads so a &lt; `5.23.0` CES S3 config can pass “verified”.

**Do not restart NooBaa / CES S3 on any protocol node.** Do **not** run `mmces service stop/start`, `mms3` restart/reload, or reboot protocol hosts for this edit. Editing the shared GPFS JSON is enough; leave the live NooBaa daemons running.

On **one** protocol node (shared file — once is enough):

```bash
SYSJSON=/ibm/scale_volume/ces/s3-config/system.json
test -f "$SYSJSON" || { echo "missing $SYSJSON"; exit 1; }

cp -a "$SYSJSON" "${SYSJSON}.bak.$(date -u +%Y%m%dT%H%M%SZ)"
jq . "$SYSJSON"   # inspect: every host current_version + config_directory.upgrade_package_version

# Bump every per-host current_version and config_directory.upgrade_package_version → 5.23.0
jq '
  walk(
    if type == "object" then
      (if has("current_version") then .current_version = "5.23.0" else . end)
      | (if has("upgrade_package_version") then .upgrade_package_version = "5.23.0" else . end)
    else . end
  )
' "$SYSJSON" > "${SYSJSON}.new" \
  && mv "${SYSJSON}.new" "$SYSJSON"

jq . "$SYSJSON"
# Expect: all current_version and upgrade_package_version == "5.23.0"
```

Then restart **only ZGW** (radosgw on `:8000`) so adoption retries — **not** NooBaa:

```bash
# After Steps 5/6 (or Day-2 stop/start): adoption should no longer complain about 5.21.4
pkill -f "$BUILD/bin/radosgw" 2>/dev/null || true
# re-run Step 6 (and 6b if needed); keep ADOPT_CFG=/ibm/scale_volume/ces/s3-config
```

Optional restore after the lab (still **no** NooBaa restart):

```bash
# cp -a /ibm/scale_volume/ces/s3-config/system.json.bak.<timestamp> \
#    /ibm/scale_volume/ces/s3-config/system.json
```

### Recommended order for this lab

1. **Greenfield** on `:8000` first (optional), **or** apply the `system.json` → `5.23.0` workaround above if you need adoption against existing NooBaa data.
2. Bind a POSIX identity for `testid` (Step 6b) for new ZGW-owned buckets; adopted NooBaa accounts use their own identities once adoption finishes.
3. Prefer stopping dual-writers on a path you adopt (NooBaa and ZGW should not both write the same bucket directory).
---

## Step 1 — Clone source

```bash
if [[ ! -d $SRC/.git ]]; then
  git clone --branch "$BRANCH" --single-branch "$REPO_URL" "$SRC"
fi
cd "$SRC"
git fetch origin "$BRANCH"
git checkout "$BRANCH"
git pull --ff-only origin "$BRANCH"
# Skip arrow/breakpad/lss (sticky so install-deps.sh cannot re-fetch them):
git config submodule.src/arrow.update none
git config submodule.src/breakpad.update none
git config submodule.src/lss.update none
rm -rf src/arrow src/breakpad src/lss
git submodule update --init --recursive --recommend-shallow
# Shallow init can leave empty trees (only .git); force-checkout those (not arrow/breakpad/lss):
git submodule foreach '
  case "$sm_path" in src/arrow|src/breakpad|src/lss) exit 0 ;; esac
  if [[ -z "$(ls -A . 2>/dev/null | grep -v "^\\.git$")" ]]; then
    echo "Re-checking out empty submodule $sm_path"
    cd "$toplevel" && git submodule update --init --force -- "$sm_path"
  fi
'
git log -1 --oneline
# then: FOR_MAKE_CHECK=false ./install-deps.sh
```

**Validation:** `git log -1` is on `**rgw-standalone`** (includes #73884).

---

## Step 2 — CMake configure (first time only)

Ensure deps from the prerequisites section are installed (`FOR_MAKE_CHECK=false ./install-deps.sh`). Then:

```bash
# If a previous configure failed or flags changed:
# rm -rf "$BUILD"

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
    -DWITH_BREAKPAD=OFF \
    -DWITH_MGR=OFF \
    -DWITH_MGR_DASHBOARD_FRONTEND=OFF \
    -DWITH_MANPAGE=OFF \
    -DWITH_RADOSGW_AMQP_ENDPOINT=OFF \
    -DWITH_RADOSGW_KAFKA_ENDPOINT=OFF \
    -DWITH_TESTS=OFF \
    -DWITH_RADOSGW_LANCEDB=OFF
fi
```

(`zgw-build-install.sh` omits the last three `OFF` flags; add them on RHEL labs — especially `**WITH_MANPAGE=OFF**` after the Sphinx error on `p1`.)

**Validation:** configure completes with no `CMake Error`; `$BUILD/CMakeCache.txt` exists. Clean reconfigure: `rm -rf "$BUILD"` then re-run (do not re-run `do_cmake` over an existing `build/` — it exits immediately).

---

## Step 3 — Build binaries required by `rgw-vstart.sh`

`rgw-vstart.sh` → `vstart.sh` needs more than `radosgw`. Building only `bin/radosgw` fails later with missing tools, for example:

| Missing binary | When it shows up |
|----------------|------------------|
| `radosgw-admin` | “setting up user testid” |
| `ceph-conf` | early `vstart.sh` (dirname / conf path setup) |

(`zgw-build-install.sh` still only builds `bin/radosgw`; use the set below for a real vstart.)

```bash
cd "$BUILD"
# Minimum seen needed for NSFS rgw-vstart on this lab:
ninja -j"$NINJA_JOBS" \
  bin/radosgw \
  bin/radosgw-admin \
  bin/ceph-conf

# Optional: main `ceph` CLI — target name varies; probe if vstart asks for it:
# ninja -t targets | grep -E '^bin/ceph[^a-z]' | head
# ninja -j"$NINJA_JOBS" bin/ceph   # may be unknown; then try whatever ninja -t targets lists

ls -l bin/radosgw bin/radosgw-admin bin/ceph-conf
./bin/radosgw --version
```

If vstart later complains about another missing `bin/…`, build that exact name (`ninja -j… bin/<name>`). On some trees `bin/ceph` is not a valid target (ninja may suggest `bin/cephadm` instead) — only build what vstart names.

**Validation:** `radosgw`, `radosgw-admin`, and `ceph-conf` exist under `$BUILD/bin/` before Step 5.

---

## Step 4 — Prep GPFS dirs, user, capabilities

```bash
mkdir -p "$NSFS_BASE" "$BUILD/dev/rgw/nsfs/"{userdb,lmdb} "$BUILD/out" "$BUILD/asok"

id rgwnsfs &>/dev/null || \
  useradd -r -u 71000 -U -s /sbin/nologin -d /home/rgwnsfs rgwnsfs

chown -R root:rgwnsfs "$GPFS_ROOT"
chmod 775 "$GPFS_ROOT" "$NSFS_BASE" || true
# Impersonated fixture uids need o+x on every ancestor of the data root
chmod o+x /ibm /ibm/scale_volume /ibm/scale_volume/rgw-nsfs
namei -l "$NSFS_BASE"

setcap 'cap_dac_read_search,cap_setuid,cap_setgid,cap_dac_override,cap_chown,cap_fowner+p' \
  "$BUILD/bin/radosgw"
getcap "$BUILD/bin/radosgw"
# Caps are ignored on nosuid mounts — refuse that early
findmnt -no OPTIONS -T "$BUILD/bin" | tr , '\n' | grep -qx nosuid && \
  echo "ERROR: $BUILD/bin is on a nosuid mount; impersonation will deny every request" || \
  echo "ok: not nosuid"
```

**Validation:** `getcap` shows the listed capabilities; `namei` shows search bits on the path. Re-run `setcap` after every rebuild.
---

## Step 5 — Bootstrap via `rgw-vstart.sh`

```bash
pkill -f "$BUILD/bin/radosgw" 2>/dev/null || true
fuser -k ${PORT}/tcp 2>/dev/null || true

cd "$BUILD"
VARGS=(--store nsfs --port "$PORT" --gpfs --gpfs-root "$GPFS_ROOT" --adoption-mode automatic)
[[ -d $ADOPT_CFG ]] && VARGS+=(--noobaa-config-root "$ADOPT_CFG")
../src/script/rgw/rgw-vstart.sh "${VARGS[@]}"
```

**Validation:** `$BUILD/ceph.conf` exists with NSFS backend. If `$ADOPT_CFG` is unset or not a directory, skip `--noobaa-config-root` (**greenfield**). Never `mkdir` a fake adopt path — see [Adoption](#adoption-optional-noobaa--zgw).

---

## Step 6 — Re-exec with impersonation

With `rgw_nsfs_impersonate=true` and default `posix-strict`, every authenticating S3 principal needs a **POSIX identity record**. Enabling impersonation alone (this step) is not enough — bind `testid` in Step 6b.

```bash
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

RGW_CMD=(
  env LD_LIBRARY_PATH="$BUILD/lib"
  "$BUILD/bin/radosgw"
    -c "$CONF"
    -n client.rgw.$PORT
    --rgw_frontends="beast port=$PORT"
    --log-file=/tmp/rgw-nsfs-$PORT.log
    --admin-socket=/tmp/rgw-nsfs-$PORT.asok
    --pid-file=/tmp/rgw-nsfs-$PORT.pid
    --rgw_nsfs_impersonate=true
    --rgw_nsfs_listing_revalidate=true
    --rgw_nsfs_inotify=false
    --rgw_nsfs_dynamic_supplemental_groups=true
    --debug-rgw=10 --debug-ms=0
)

# Preferred: run as rgwnsfs. If /root is mode 700, runuser cannot reach
# $BUILD under /root — chmod o+x /root, or start as root for the lab.
if runuser -u rgwnsfs -- test -x "$BUILD/bin/radosgw" 2>/dev/null; then
  runuser -u rgwnsfs -- "${RGW_CMD[@]}"
else
  echo "WARN: starting radosgw as root (lab fallback when rgwnsfs cannot search $BUILD)"
  "${RGW_CMD[@]}"
fi
```

---

## Step 6b — Bind POSIX identity for `testid` (required for CreateBucket)

Automated `ceph-zypper` zipper bring-up runs this step (and creates fixture bucket `zgw-testid`). Manual labs still need it when bringing up by hand.

vstart creates S3 user `testid` with fixed keys and `nsfs` caps, but **does not** bind a Unix uid/gid unless you used `rgw-vstart.sh --with-impersonation`. Without the bind, CreateBucket returns **`403 AccessDenied`** (awscli often crashes with `argument of type 'NoneType' is not iterable` because RGW returns an empty `<Message>`).

Default vstart keys (from `nsfs-impersonate-fixture.py` / posixDB):

| Field | Value |
|-------|--------|
| access key | `0555b35654ad1656d804` |
| secret key | `h7GhxuBLTrlhVUyxSPUKUV8r/2EI4ngqJxD7iBdBYLhwluN30JaT3Q==` |
| fixture uid | `70101` (`rgwalice`) |

```bash
# Local Unix user for the bound uid (same as upstream --with-impersonation fixture)
getent group rgwfix >/dev/null || groupadd -g 70010 rgwfix
getent passwd rgwalice >/dev/null || \
  useradd -u 70101 -M -N -s /sbin/nologin -G rgwfix rgwalice

# Binds testid → 70101 via PUT /admin/nsfs/identity, then creates a fixture bucket.
# PutObject on the fixture may still return 500 on some GPFS labs; the bind +
# CreateBucket success is what unblocks client IO.
cd "$BUILD"
python3 "$SRC/src/script/rgw/nsfs-impersonate-fixture.py" \
  127.0.0.1 "$PORT" \
  0555b35654ad1656d804 \
  'h7GhxuBLTrlhVUyxSPUKUV8r/2EI4ngqJxD7iBdBYLhwluN30JaT3Q==' \
  impersonate-fixture \
  testid 70101 || true

./bin/radosgw-admin -c ./ceph.conf user info --uid=testid | head
./bin/radosgw-admin -c ./ceph.conf bucket list
```

Confirm keys on the client match `user info` before S3 calls.

---

## Step 7 — Verify

On **`p1`**:

```bash
sleep 2
pgrep -a radosgw
ss -ltnH "sport = :$PORT"
curl -s -o /dev/null -w "HTTP %{http_code}\n" "http://127.0.0.1:${PORT}/" || true
# HTTP 200 on GET / only means the daemon is up — not that CreateBucket works.
```

From a **client** (`client-1-0` `10.243.104.125` or controller), with **testid** keys:

```bash
export AWS_ACCESS_KEY_ID=0555b35654ad1656d804
export AWS_SECRET_ACCESS_KEY='h7GhxuBLTrlhVUyxSPUKUV8r/2EI4ngqJxD7iBdBYLhwluN30JaT3Q=='
export AWS_DEFAULT_REGION=us-east-1

curl -sS --connect-timeout 5 -o /dev/null -w "%{http_code}\n" \
  http://10.243.104.123:8000/

aws --endpoint-url http://10.243.104.123:8000 --region us-east-1 --no-verify-ssl \
  s3api list-buckets

# If create fails with "NoneType is not iterable", re-run with --debug:
# real fault is usually 403 AccessDenied (missing Step 6b bind).
aws --endpoint-url http://10.243.104.123:8000 --region us-east-1 --no-verify-ssl \
  s3api create-bucket --bucket zgw-testid-1

aws --endpoint-url http://10.243.104.123:8000 --region us-east-1 --no-verify-ssl \
  s3api list-buckets
```

Compare (still NooBaa):

```bash
curl -sS --connect-timeout 5 -o /dev/null -w "%{http_code}\n" \
  http://10.243.104.127:6001/
```

| Stack | Example URL on this cluster |
|-------|-----------------------------|
| NooBaa (CES) | `http://10.243.104.127:6001` |
| ZGW (lab script) | `http://10.243.104.123:8000` |

S3 IO against ZGW needs **testid** (or other RGW user DB) keys — **not** `mms3 account list` keys.

---

## Day-2 — stop / start / remove / redeploy

**Stop:** `pkill -f "$BUILD/bin/radosgw"`; `fuser -k ${PORT}/tcp`
**Start:** re-run Step 6 → Step 6b (and Step 4 `setcap` if the binary was rebuilt)
**Objects (this lab):** `$NSFS_BASE` → `/ibm/scale_volume/rgw-nsfs/root`
**NooBaa objects (unchanged):** `/ibm/scale_volume/s3/zypper-test`

### Remove ZGW entirely (leave NooBaa alone)

```bash
export SRC=/root/ceph-nsfs BUILD=$SRC/build
export GPFS_ROOT=/ibm/scale_volume/rgw-nsfs PORT=8000

pkill -f "$BUILD/bin/radosgw" 2>/dev/null || true
fuser -k ${PORT}/tcp 2>/dev/null || true
rm -f /tmp/rgw-nsfs-${PORT}.{log,pid,asok}

# ZGW data + vstart state only — never /ibm/scale_volume/s3 or ces/s3-config
rm -rf "$GPFS_ROOT"
rm -rf "$BUILD/dev" "$BUILD/out" "$BUILD/asok" "$BUILD/ceph.conf" \
       "$BUILD/keyring" "$BUILD/ceph.client.admin.keyring" 2>/dev/null || true

userdel rgwalice 2>/dev/null || true
groupdel rgwfix 2>/dev/null || true
# Optional full wipe of the source tree: rm -rf "$SRC"
```

### Redeploy (reuse existing build tree)

Re-run **Steps 4 → 6b → 7** with the same exports. If you deleted `$SRC`, re-do Steps 1–3 first (`ceph/ceph` @ `rgw-standalone`).
---

## CES NooBaa vs lab ZGW (this cluster)

|                         | NooBaa (today)             | ZGW (recommended bring-up)                                                             |
| ----------------------- | -------------------------- | -------------------------------------------------------------------------------------- |
| Source                  | IBM Scale CES package      | `ceph/ceph` @ `**rgw-standalone**` ([#73884](https://github.com/ceph/ceph/pull/73884)) |
| Nodes                   | `p1`/`p2`                  | **Same** protocol nodes                                                                |
| Admin CLI               | `mms3` / `mmces`           | `radosgw` + `ceph.conf`                                                                |
| Client endpoint         | CES `10.243.104.127:6001`  | Host `10.243.104.123:8000`                                                             |
| Data path               | `/ibm/scale_volume/s3/...` | `/ibm/scale_volume/rgw-nsfs/root/...`                                                  |
| Wired into CES IP pool? | Yes                        | **Not yet** (lab daemon only)                                                          |

Use Zipper markers for ZGW live S3 (not plain `-m s3`):

```bash
ceph-zypper run-tests ... -m zipper          # all Zipper S3 suites
ceph-zypper run-tests ... -m zipper_sanity   # one suite
ceph-zypper run-tests ... -m zipper_accounts # radosgw-admin user admin
ceph-zypper run-tests ... -m zipper_security # HTTP :8000 + HTTPS :8443
```

Automated bring-up dual-listens **HTTP `:8000`** and **HTTPS `:8443`** (lab
self-signed under `$BUILD/zgw-lab.crt`). Account admin is
`library/zipper/admin.py` (`radosgw-admin` + NSFS identity bind), not `mms3`.

See [zipper-nsfs.md](zipper-nsfs.md) and [tests/s3/README.md](../tests/s3/README.md). Plain `-m s3` stays CES NooBaa.

---

## Troubleshooting

| Symptom                               | Likely cause                                                                  |
| ------------------------------------- | ----------------------------------------------------------------------------- |
| `dnf` / missing `-devel` packages     | Subscription/repos not enabled (BaseOS, AppStream, CRB, EPEL)                 |
| `Could not find SPHINX_BUILD`         | Install `python3-sphinx` **or** `-DWITH_MANPAGE=OFF` (seen on `p1`)           |
| `lancedb requires cargo >= 1.91`      | `-DWITH_RADOSGW_LANCEDB=OFF` or install recent cargo                          |
| Dashboard / `npm` errors              | `-DWITH_MGR_DASHBOARD_FRONTEND=OFF`                                           |
| `mgr-rook-client` / empty `rook_client` | `-DWITH_MGR=OFF` (RGW-only; skip mgr ExternalProject)                      |
| Missing `src/isa-l/crc/*.asm`         | Empty shallow submodule — `git submodule update --init --force -- src/isa-l`  |
| `'build' dir already exists`          | `rm -rf build` before re-`do_cmake`, or only run `ninja` if cache is good     |
| `do_cmake.sh` / link errors           | Incomplete `./install-deps.sh`; missing Boost/OpenSSL/EXPAT/OATH/etc.         |
| `liburing` configure/link fail        | Install `liburing` + `liburing-devel`                                         |
| `mkdir` / vstart fails on `GPFS_ROOT` | Still using script `/ibm/fs1/...` — this cluster only has `/ibm/scale_volume` |
| Wrong git tree / missing NSFS flags   | Cloned `wip-nsfs-round2` instead of `**rgw-standalone**`                      |
| Port busy                             | Something on `:8000`; NooBaa uses `:6001` so that alone is fine               |
| Build OOM on `p1`                     | Lower `NINJA_JOBS` (e.g. `4` or `2`)                                          |
| `setcap` lost after ninja             | Re-run Step 4                                                                 |
| Confusion with NooBaa keys            | `mms3 account list` keys are for `:6001` only                                 |
| Empty `ADOPT_CFG` / adopt skipped     | Path missing or empty `mkdir` — use `/ibm/scale_volume/ces/s3-config` when present |
| Adoption `NooBaa … not verified` / did not finish | Recorded version **&lt; 5.23.0** in `system.json` — real upgrade, [lab spoof to 5.23.0](#lab-workaround-spoof-5230-in-systemjson-no-noobaa-restart) (**no** NooBaa restart), or greenfield `testid` |
| `runuser: … Permission denied` on `/root/...` | `chmod o+x /root` or start the daemon as root (Step 6 lab fallback) |
| CreateBucket `AccessDenied` / awscli `NoneType is not iterable` | Missing Step 6b POSIX identity bind; use `--debug` to see empty-`<Message>` 403 |
| ListBuckets `[]` but admin shows `zypper-test` | Adopted/NooBaa bucket is not owned by `testid`; create a new ZGW bucket after Step 6b |
| `radosgw-admin: No such file` in vstart | `ninja … bin/radosgw bin/radosgw-admin` (Step 3) |
| `ceph-conf: No such file` in vstart | `ninja … bin/ceph-conf` (and any other `bin/…` it names) |

---

## Related

- Repo: [ibmstorage/ceph-qe-zipper](https://github.com/ibmstorage/ceph-qe-zipper)
- Script (legacy defaults): [`build/zgw-build-install.sh`](../build/zgw-build-install.sh)
- Upstream PR: [ceph/ceph#73884](https://github.com/ceph/ceph/pull/73884) → branch `rgw-standalone`
- CES S3: [ces-protocols.md](ces-protocols.md)
- Manual CES S3 IO: [s3-test-cases/00-common-setup.md](s3-test-cases/00-common-setup.md)
