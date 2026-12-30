#!/usr/bin/env bash
# Only run on a disposable Android emulator with two signed artifacts.
set -euo pipefail
test "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" = 1
pkg=com.agentsanywhere.fork
component="$pkg/com.agentsanywhere.app.MainActivity"
mkdir -p upgrade-report
mapfile -t before < <(find baseline -name '*-release.apk')
mapfile -t after < <(find candidate -name '*-release.apk')
test "${#before[@]}" = 1
test "${#after[@]}" = 1
adb shell wm size 1280x2832
adb shell wm density 512
adb shell settings put global window_animation_scale 0
adb shell settings put global transition_animation_scale 0
adb shell settings put global animator_duration_scale 0
adb shell input keyevent 82
version() {
  adb shell dumpsys package "$pkg" | sed -n 's/.*versionCode=\([0-9]*\).*/\1/p' | head -1
}
uid_of_package() {
  adb shell pm list packages -U "$pkg" | tr -d '\r'
}
open_app() {
  adb shell am start -W -n "$component" > "upgrade-report/$1.txt"
  grep -q 'Status: ok' "upgrade-report/$1.txt"
  sleep 5
  adb shell pidof "$pkg" >/dev/null
  adb shell uiautomator dump /sdcard/window.xml >/dev/null
  adb exec-out cat /sdcard/window.xml > "$RUNNER_TEMP/$1.xml"
  grep -q "package=\"$pkg\"" "$RUNNER_TEMP/$1.xml"
  grep -q 'Agents Anywhere' "$RUNNER_TEMP/$1.xml"
  adb exec-out screencap -p > "upgrade-report/$1.png"
  python3 -c 'import struct,sys; assert struct.unpack(">II",open(sys.argv[1],"rb").read(24)[16:])==(1280,2832)' "upgrade-report/$1.png"
}
adb install "${before[0]}"
old=$(version)
test -n "$old"
prior=$(uid_of_package)
test -n "$prior"
open_app before
adb install -r "${after[0]}"
new=$(version)
test "$new" -gt "$old"
test "$prior" = "$(uid_of_package)"
open_app after
adb shell settings put system font_scale 1.3
adb shell am force-stop "$pkg"
open_app large
echo "versionCode $old -> $new, UID unchanged, login visible, 1280x2832 at 512 dpi" | tee upgrade-report/result.txt
