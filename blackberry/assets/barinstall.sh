#!/bin/sh
set -eu
PATH=/bin:/usr/bin:/sbin:/usr/sbin:/base/bin:/base/usr/bin:$PATH
export PATH

usage() {
  echo "Usage: $0 /path/to/file.bar" >&2
}

die() {
  echo "barinstall: $*" >&2
  exit 1
}

choose_qexec_ctx() {
  # Old firmwares used /q/__upd. Newer ones may not have /q, but still provide setuid wrappers under /bin/.
  #
  # The wrapper must accept a shell command on stdin and execute it with elevated permissions.
  # Prefer *upd/pps contexts since writing installer requests requires access to /pps/system/installer/...
  # Root kit v4 has no __upd; its __root can write the request (owned by upd, see below) and start sud.
  # A wrapper counts only if it really runs: v4 trusts __root only while root is enabled.
  for p in /q/__upd /bin/__upd /bin/__root /base/bin/__root /bin/__pps /bin/__android_install /bin/__apps; do
    if [ -x "$p" ] && [ "$(echo 'echo ok' | "$p" 2>/dev/null)" = "ok" ]; then
      echo "$p"
      return 0
    fi
  done
  echo ""
  return 0
}

BAR_PATH="${1-}"
if [ -z "$BAR_PATH" ]; then
  usage
  exit 2
fi

case "$BAR_PATH" in
  file://*) BAR_PATH="${BAR_PATH#file://}" ;;
esac

if [ ! -f "$BAR_PATH" ]; then
  die "BAR not found: $BAR_PATH"
fi

if ! sed -n '1p' /dev/null >/dev/null 2>&1; then
  die "Missing 'sed' (required to parse META-INF/MANIFEST.MF)"
fi

TMP_MF="/tmp/barinstall_manifest.$$"
TMP_REQ="/tmp/barinstall_req.$$"
cleanup() {
  rm -f "$TMP_MF" "$TMP_REQ" >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM
if ! unzip -p "$BAR_PATH" META-INF/MANIFEST.MF 2>/dev/null >"$TMP_MF"; then
  die "Failed to read META-INF/MANIFEST.MF via unzip from: $BAR_PATH"
fi

pkg_id="$(sed -n '/^Package-Id:/ { s/^Package-Id:[[:space:]]*//; s/\r$//; p; q; }' "$TMP_MF" 2>/dev/null || true)"
pkg_name="$(sed -n '/^Package-Name:/ { s/^Package-Name:[[:space:]]*//; s/\r$//; p; q; }' "$TMP_MF" 2>/dev/null || true)"
pkg_ver="$(sed -n '/^Package-Version-Id:/ { s/^Package-Version-Id:[[:space:]]*//; s/\r$//; p; q; }' "$TMP_MF" 2>/dev/null || true)"

if [ -z "$pkg_id" ]; then
  die "Can't parse Package-Id from META-INF/MANIFEST.MF"
fi

# Values become paths and installer command arguments. Reject anything outside package identifiers.
for token in "$pkg_id" "$pkg_name" "$pkg_ver"; do
  case "$token" in *[!A-Za-z0-9._-]*|"") die "Invalid package manifest identifier" ;; esac
  [ "${#token}" -le 180 ] || die "Package identifier is too long"
done
INSTALL_DIR="/var/android"
INSTALLER_PPS="/pps/system/installer/upd/current"
DEST_BAR="$INSTALL_DIR/$pkg_id.bar"
RUNTIME_OBJ="$INSTALLER_PPS/runtimeInstall.$pkg_id"

QEXEC_CTX="$(choose_qexec_ctx)"
if [ -n "$QEXEC_CTX" ]; then
  echo "qexec: $QEXEC_CTX"
else
  echo "qexec: (direct)"
fi

qexec() {
  ctx="$1"
  shift
  if [ -x "$ctx" ]; then
    # Execute command string via the impersonation wrapper (expects command on stdin).
    # The wrapper's shell inherits our PATH, which an app may not have set.
    echo "PATH=$PATH; export PATH; $*" | "$ctx" >/dev/null 2>&1 || return $?
    return 0
  fi
  # Fallback: run directly (works only if current user has permissions).
  sh -c "$*" >/dev/null 2>&1
}

qcat() {
  ctx="$1"
  file="$2"
  if [ -x "$ctx" ]; then
    echo "cat \"$file\" 2>/dev/null" | "$ctx" 2>/dev/null || true
    return 0
  fi
  cat "$file" 2>/dev/null || true
}

# A few BB10 installer builds finish the package and write result::success
# after this script's PPS polling window has expired. Treat that as success
# only when the exact BAR package ID and version ID are live under /apps.
is_requested_build_live() {
  [ -n "$pkg_name" ] && [ -n "$pkg_ver" ] || return 1
  for app_dir in /apps/"$pkg_name".* /apps/"$pkg_name"; do
    [ -d "$app_dir" ] || continue
    for manifest in \
      "$app_dir/META-INF/MANIFEST.MF" \
      "$app_dir/native/META-INF/MANIFEST.MF" \
      "$app_dir/app/native/META-INF/MANIFEST.MF"; do
      [ -r "$manifest" ] || continue
      live_id="$(sed -n '/^Package-Id:/ { s/^Package-Id:[[:space:]]*//; s/\r$//; p; q; }' "$manifest" 2>/dev/null || true)"
      live_ver="$(sed -n '/^Package-Version-Id:/ { s/^Package-Version-Id:[[:space:]]*//; s/\r$//; p; q; }' "$manifest" 2>/dev/null || true)"
      if [ "$live_id" = "$pkg_id" ] && [ "$live_ver" = "$pkg_ver" ]; then
        return 0
      fi
    done
  done
  return 1
}

echo "Package-Id: $pkg_id"
if [ -n "$pkg_name" ]; then
  echo "Package-Name: $pkg_name"
fi
if [ -n "$pkg_ver" ]; then
  echo "Package-Version-Id: $pkg_ver"
fi
echo "Source: $BAR_PATH"
echo "Dest:   $DEST_BAR"
echo

# Ensure install dir exists and is writable for installer (common requirement with unsigned installer module).
mkdir -p "$INSTALL_DIR" >/dev/null 2>&1 || true
chmod 777 "$INSTALL_DIR" >/dev/null 2>&1 || true
qexec "$QEXEC_CTX" "mkdir -p \"$INSTALL_DIR\"; chmod 777 \"$INSTALL_DIR\"" || true

# Copy the BAR to a path accessible by installer (keep it stable for overwrites).
rm -f "$DEST_BAR" >/dev/null 2>&1 || true
if ! cp -f "$BAR_PATH" "$DEST_BAR" >/dev/null 2>&1; then
  qexec "$QEXEC_CTX" "rm -f \"$DEST_BAR\"; cp -f \"$BAR_PATH\" \"$DEST_BAR\"" \
    || die "Failed to copy BAR into $INSTALL_DIR (need permissions or /q wrappers)"
fi
chmod 777 "$DEST_BAR" >/dev/null 2>&1 || qexec "$QEXEC_CTX" "chmod 777 \"$DEST_BAR\"" || true

# Create installer request in PPS (action::install + package_location).
cat >"$TMP_REQ" <<EOF
@$pkg_id
action::install
package_location::$DEST_BAR
extras::
EOF

qexec "$QEXEC_CTX" "rm -f \"$RUNTIME_OBJ\"" || true
# A leftover request still holds the previous result::success.
if [ -n "$(qcat "$QEXEC_CTX" "$RUNTIME_OBJ")" ]; then
  die "Cannot remove the previous installer request: $RUNTIME_OBJ"
fi
# The object must belong to upd and be writable before it is filled: the installer cannot
# update a request owned by root (EACCES). Under __upd the chown is a no-op.
qexec "$QEXEC_CTX" ": >> \"$RUNTIME_OBJ\"; chown upd:upd \"$RUNTIME_OBJ\" 2>/dev/null; chmod 777 \"$RUNTIME_OBJ\"; cat \"$TMP_REQ\" >> \"$RUNTIME_OBJ\"" \
  || die "Failed to write installer request into PPS: $RUNTIME_OBJ"

echo "Installing..."
echo "Waiting for result in: $RUNTIME_OBJ"

tries=0
max_tries=180  # ~3 minutes at 1s interval
while [ "$tries" -lt "$max_tries" ]; do
  tries=$((tries + 1))
  # Fetch PPS object and extract the first result line.
  result_line="$(qcat "$QEXEC_CTX" "$RUNTIME_OBJ" | sed -n '/^result::/ { p; q; }' 2>/dev/null || true)"
  if [ -n "$result_line" ]; then
    echo "$result_line"
    case "$result_line" in
      *result::success*)
        # Writing to /pps/system/installer/upd/current/ triggers ppsnetd → sud.sh.
        # Remove the handover file so sud.py uses the longer 300s timeout instead
        # of restarting every 60s (saves battery).
        rm -f /dev/shmem/sud_handover 2>/dev/null || true
        echo "OK"
        exit 0
        ;;
      *result::failure*)
        if is_requested_build_live; then
          echo "barinstall: Installer reported failure, but the requested build is live"
          echo "OK (confirmed installed)"
          exit 0
        fi
        die "FAILED"
        ;;
    esac
  fi

  # Root kit v4 terminates sud.py at boot and nothing restarts it for new requests.
  # On v1-3 the system has started it by now, so this does nothing there.
  if [ "$tries" -eq 5 ]; then
    qexec "$QEXEC_CTX" "pidin -F '%A' | grep -q '[s]ud.py' || { /bin/sh /base/usr/sbin/sud.sh > /dev/null 2>&1 & }" \
      && echo "installer daemon checked" || true
  fi

  sleep 1
done

if is_requested_build_live; then
  echo "barinstall: Timed out waiting for installer result, but the requested build is live"
  echo "OK (confirmed installed)"
  exit 0
fi

die "Timed out waiting for installer result"
