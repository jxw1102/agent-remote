#!/usr/bin/env bash
# Build Agent Remote (unified multi-harness client) as an unsigned .bar.
#
#   ./build-bar-docker.sh           → ../dist/AgentRemote.bar
#   ./build-bar-docker.sh unified   → same
#
# Single-provider ClaudeRemote / GrokRemote variants are retired — one app
# talks to agentremoted and picks the harness (Claude / Grok / Codex) at
# session start.
#
# Uses the same local NDK image the Term49 project builds with
# (delaya73/bbndk — already pulled). Works on Apple Silicon via
# linux/amd64 emulation; the NDK host tools are 32-bit x86, which Rosetta
# cannot run — if you get "exec format error", turn OFF "Use Rosetta for
# x86/amd64 emulation" in Docker Desktop → Settings → General.
set -euo pipefail

VARIANT="${1:-unified}"
if [[ "$VARIANT" == "workshop" ]]; then
  TARGET=CyberBerry
  BAR=Workshop
elif [[ "$VARIANT" == "all" || "$VARIANT" == "unified" ]]; then
  VARIANT=unified
  TARGET=AgentRemote
elif [[ "$VARIANT" == "grok" || "$VARIANT" == "claude" ]]; then
  echo "note: single-provider $VARIANT bars are retired; building AgentRemote (unified)" >&2
  VARIANT=unified
  TARGET=AgentRemote
else
  echo "usage: $0 [unified|workshop|all]" >&2
  exit 2
fi
BAR="${BAR:-$TARGET}"

APP_DIR="$(cd "$(dirname "$0")" && pwd)"

# Cascades QML only parses on the phone; catch syntax/type errors before packaging.
echo "[build] validating QML against device types"
python3 "$APP_DIR/tools/check-qml.py" "$APP_DIR"/assets/*.qml || {
  echo "FATAL: QML validation failed - fix the errors above before delivering a bar" >&2
  exit 3
}
WS_DIR="$(cd "$APP_DIR/../.." && pwd)"
# Shared helper sources (socks10808): ../../third_party in the monorepo,
# ../third_party in the public mirror.
THIRD_PARTY="$WS_DIR/third_party"
[ -d "$THIRD_PARTY/socks10808" ] || THIRD_PARTY="$(cd "$APP_DIR/.." && pwd)/third_party"
if [ ! -f "$THIRD_PARTY/socks10808/socks10808.c" ]; then
    echo "ERROR: third_party/socks10808 not found beside the repo (looked in $WS_DIR and $APP_DIR/..)" >&2
    exit 2
fi
OUTDIR="${OUTDIR:-$(cd "$APP_DIR/.." && pwd)/dist}"
mkdir -p "$OUTDIR"
# Container users (e.g. admin in delaya73/bbndk) often cannot write a 0755
# host mount owned by the CI runner — world-writable output fixes that on GHA.
chmod a+rwx "$OUTDIR" 2>/dev/null || true

IMAGES="${BB10_NDK_IMAGE:-delaya73/bbndk:latest accupara/bbndk:latest}"

# The whole build runs inside the container; only the sources and the
# output dir are mounted. VARIANT/TARGET are baked in via envsubst-free
# interpolation below (single-quoted heredoc keeps $NDK vars literal).
INNER='
set -euo pipefail
log() { echo "[docker-build] $*"; }

# 1. Locate the NDK inside the image (same lookup Term49 ships:
#    delaya73/bbndk keeps it at /home/admin/bin/bbndk)
ENV_SH=$(ls /home/*/bin/bbndk/bbndk-env*.sh /opt/bbndk/bbndk-env*.sh \
            /root/bbndk/bbndk-env*.sh 2>/dev/null | head -1 || true)
if [ -z "$ENV_SH" ]; then
    ENV_SH=$(find /opt /root /bbndk /home -maxdepth 5 -name "bbndk-env*.sh" 2>/dev/null | head -1 || true)
fi
if [ -n "$ENV_SH" ]; then
    log "sourcing $ENV_SH"
    set +u; source "$ENV_SH"; set -u
else
    QNX_HOST=$(find / -maxdepth 6 -type d -path "*host_10*/linux/x86" 2>/dev/null | head -1 || true)
    QNX_TARGET=$(find / -maxdepth 6 -type d -name qnx6 -path "*target_10*" 2>/dev/null | head -1 || true)
    [ -n "$QNX_HOST" ] && [ -n "$QNX_TARGET" ] || { log "FATAL: no NDK in this image"; exit 2; }
    export QNX_HOST QNX_TARGET
    export QNX_CONFIGURATION="$HOME/.rim"
    export PATH="$QNX_HOST/usr/bin:$PATH"
fi
log "QNX_HOST=$QNX_HOST"
log "QNX_TARGET=$QNX_TARGET"
export CPUVARDIR=armle-v7

# 2. Sanity: can this kernel run the 32-bit host tools?
if ! "$QNX_HOST/usr/bin/qmake" -v >/dev/null 2>&1; then
    log "FATAL: cannot execute 32-bit NDK tools."
    log "On Apple Silicon: Docker Desktop -> Settings -> General ->"
    log "disable \"Use Rosetta for x86/amd64 emulation\", then retry."
    "$QNX_HOST/usr/bin/qmake" -v || true
    exit 3
fi

# 3. Build out-of-tree (the mount stays clean)
BUILD=/tmp/build
rm -rf "$BUILD"; mkdir -p "$BUILD"
cp -a /src/. "$BUILD/"
cp -a /third_party /tmp/third_party
cd "$BUILD"
rm -rf arm Makefile Makefile.* release debug 2>/dev/null || true
mkdir -p arm/o.le-v7 arm/o.le-v7-g release debug
sed -i "s|^SOCKS10808_ROOT = .*|SOCKS10808_ROOT = /tmp/third_party/socks10808|" app.pro

SPEC=blackberry-armv7le-qcc
[ -d "$QNX_TARGET/usr/share/qt4/mkspecs/$SPEC" ] || SPEC=blackberry-armle-v7-qcc
log "mkspec: $SPEC"
qmake -spec "$SPEC" CONFIG+=device CONFIG+=release CONFIG-=debug "VARIANT=__VARIANT__" "WORKSHOP_SERVER_URL=https://69.10.41.70:8443" app.pro
if [ -f Makefile.Release ]; then make -f Makefile.Release -j2; else make -j2; fi

BIN=""
for c in arm/o.le-v7/__TARGET__ arm/o.le-v7-g/__TARGET__ __TARGET__; do
    [ -f "$c" ] && { BIN="$c"; break; }
done
[ -n "$BIN" ] || { log "FATAL: no binary"; exit 4; }
log "binary: $BIN"
# Keep unstripped ELF for crash symbolication; never fail the bar on this.
cp -a "$BIN" /tmp/__TARGET__.symbols.elf
cp -a /tmp/__TARGET__.symbols.elf /out/__TARGET__.symbols.elf 2>/dev/null \
  || log "note: could not write symbols.elf to /out (permission?)"

# 4. Package (unsigned, dev-mode — the flow proven on-device)
# Build the .bar under /tmp first so a non-writable /out cannot abort packaging.
STAGE=/tmp/stage
rm -rf "$STAGE"; mkdir -p "$STAGE"
cp -a "$BIN" "$STAGE/__TARGET__"
cp -a variant/__VARIANT__/bar-descriptor.xml "$STAGE/"
cp -a variant/__VARIANT__/splash-*.png "$STAGE/"
cp -a assets "$STAGE/assets"
cp -a variant/__VARIANT__/icon.png "$STAGE/icon.png"
cd "$STAGE"
blackberry-nativepackager -package /tmp/__TARGET__.bar \
    -devMode \
    bar-descriptor.xml \
    -e __TARGET__ app \
    -e icon.png icon.png \
    -e splash-768x1280.png splash-768x1280.png \
    -e splash-720x1280.png splash-720x1280.png \
    -e splash-720x720.png splash-720x720.png \
    -e splash-1440x1440.png splash-1440x1440.png \
    -C . assets
cp -a /tmp/__TARGET__.bar /out/__TARGET__.bar \
  || { log "FATAL: cannot write /out/__TARGET__.bar"; ls -la /out || true; exit 5; }
# Retry symbols now that /out may have been fixed
cp -a /tmp/__TARGET__.symbols.elf /out/__TARGET__.symbols.elf 2>/dev/null || true
log "OK: __TARGET__.bar"
'
INNER="${INNER//__VARIANT__/$VARIANT}"
INNER="${INNER//__TARGET__/$TARGET}"

for IMG in $IMAGES; do
    echo "=== trying image: $IMG ==="
    if docker run --rm --platform linux/amd64 \
        -v "$APP_DIR":/src:ro \
        -v "$THIRD_PARTY":/third_party:ro \
        -v "$OUTDIR":/out \
        "$IMG" bash -c "$INNER"; then
        if [[ "$BAR" != "$TARGET" ]]; then
            mv "$OUTDIR/$TARGET.bar" "$OUTDIR/$BAR.bar"
        fi
        echo "OK: $OUTDIR/$BAR.bar (built in $IMG)"
        ls -la "$OUTDIR/$BAR.bar"
        # ~/Public is the sideload pickup folder (and the Claude daemon's
        # drop dir, so the phone can fetch its own next build). Copying here
        # keeps it from ever holding a stale bar. PUBLIC_DIR= to override,
        # PUBLIC_DIR="" to skip.
        PUBLIC_DIR="${PUBLIC_DIR-$HOME/Public}"
        if [[ -n "$PUBLIC_DIR" && -d "$PUBLIC_DIR" ]]; then
            cp "$OUTDIR/$BAR.bar" "$PUBLIC_DIR/"
            echo "OK: copied to $PUBLIC_DIR/$BAR.bar"
        fi
        exit 0
    fi
    echo "--- $IMG failed, trying next ---"
done

echo "ERROR: no image produced a build" >&2
exit 1
