#!/usr/bin/env python3
"""Exercise the rooted helpers in disposable PPS/root-wrapper fixtures.

This tests request content, manifest validation, completion and launch confirmation.
It does not claim that Linux emulates QNX's installer or a physical Passport.
"""
import pathlib
import subprocess
import tempfile
import zipfile

root = pathlib.Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="workshop-installer-") as temp:
    fixtures = pathlib.Path(temp)
    for name, package in (("good", "com.example.sleep"), ("bad", "com.example; touch /tmp/pwned")):
        with zipfile.ZipFile(fixtures / (name + ".bar"), "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("META-INF/MANIFEST.MF", "Package-Id: testpkg\nPackage-Name: " + package + "\nPackage-Version-Id: version1\n")
    script = r'''
set -eu
mkdir -p /pps/system/installer/upd/current /pps/services/launcher /apps/com.example.sleep.testpkg
printf '#!/bin/sh\nexec /bin/sh\n' > /bin/__root
chmod 755 /bin/__root
(
  n=0
  while [ "$n" -lt 100 ]; do
    request=/pps/system/installer/upd/current/runtimeInstall.testpkg
    if [ -f "$request" ] && grep -q '^package_location::/var/android/testpkg.bar$' "$request"; then
      printf '\nresult::success\n' >> "$request"
      exit 0
    fi
    n=$((n+1)); sleep 0.1
  done
  exit 1
) &
daemon=$!
/bin/sh /src/barinstall.sh /fixtures/good.bar
wait "$daemon"
grep -q '^action::install$' /pps/system/installer/upd/current/runtimeInstall.testpkg
if /bin/sh /src/barinstall.sh /fixtures/bad.bar; then echo 'unsafe manifest accepted' >&2; exit 1; fi
[ ! -e /tmp/pwned ]
printf '#!/bin/sh\nprintf "123 /apps/com.example.sleep.testpkg/native/app\\n"\n' > /bin/pidin
chmod 755 /bin/pidin
/bin/sh /src/launchbar.sh com.example.sleep.testpkg
grep -q '^dat::com.example.sleep.testpkg$' /pps/services/launcher/control
printf '#!/bin/sh\nprintf "123 com.example.sleep.testpkg\\n"\n' > /bin/pidin
/bin/sh /src/launchbar.sh com.example.sleep.testpkg
if /bin/sh /src/launchbar.sh 'com.example; touch /tmp/pwned'; then echo 'unsafe launch identity accepted' >&2; exit 1; fi
if /bin/sh /src/launchbar.sh com.example.missing; then echo 'missing installed identity accepted' >&2; exit 1; fi
printf '#!/bin/sh\nexit 0\n' > /bin/pidin
if /bin/sh /src/launchbar.sh com.example.sleep.testpkg; then echo 'unconfirmed launch accepted' >&2; exit 1; fi
[ ! -e /tmp/pwned ]
echo 'PASS: install request, manifest injection rejection, exact launch identity, missing-app rejection, unconfirmed-launch rejection'
'''
    subprocess.run(["docker", "run", "--rm", "--network", "none", "-v", str(root / "assets") + ":/src:ro", "-v", str(fixtures) + ":/fixtures:ro", "alpine:latest", "/bin/sh", "-c", script], check=True)
