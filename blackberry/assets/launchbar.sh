#!/bin/sh
# Rooted launcher pattern from bb10-assistant/phone/verify-on-device.sh.
# Accept an exact installed app directory identity, never a shell command/invoke target guess.
set -eu
PATH=/bin:/usr/bin:/sbin:/usr/sbin:/base/bin:/base/usr/bin:$PATH
export PATH
app=${1-}
case "$app" in ''|*[!A-Za-z0-9._-]*) echo 'Invalid application identity' >&2; exit 2;; esac
[ "${#app}" -le 360 ] && [ -d "/apps/$app" ] || { echo 'Installed application was not found' >&2; exit 2; }
wrapper=''
for p in /bin/__root /base/bin/__root /q/__upd /bin/__upd /q/__apps /bin/__apps; do
  if [ -x "$p" ] && [ "$(echo 'echo ok' | "$p" 2>/dev/null)" = ok ]; then wrapper=$p; break; fi
done
run() {
  if [ -n "$wrapper" ]; then echo "$1" | "$wrapper"; else /bin/sh -c "$1"; fi
}
# The fully validated identity is a native launch id, matching the installed /apps directory.
run "cat >> /pps/services/launcher/control <<'WORKSHOP_LAUNCH_EOF'
msg::start
id::1
dat::$app
WORKSHOP_LAUNCH_EOF" || exit 1
n=0
while [ "$n" -lt 10 ]; do
  if run "pidin ar" 2>/dev/null | {
    while read -r pid argv0 rest; do
      case "$pid" in ''|*[!0-9]*) continue ;; esac
      case "$argv0" in "$app"|"/apps/$app/"*) exit 0 ;; esac
    done
    exit 1
  }; then echo 'Opened'; exit 0; fi
  n=$((n+1)); sleep 1
done
echo 'Launch requested, but app process could not be confirmed' >&2
exit 1
