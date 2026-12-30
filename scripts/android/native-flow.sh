#!/usr/bin/env bash
set -euo pipefail
[[ "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" == 1 ]]
mkdir -p native-flow
adb shell wm size 1280x2832
adb shell wm density 512
adb shell settings put system font_scale 1.0
adb install -t android/app/build/outputs/apk/debug/*-debug.apk
adb install -t android/app/build/outputs/apk/androidTest/debug/*-debug-androidTest.apk
package=com.agentsanywhere.fork
adb shell am instrument -w -e class com.agentsanywhere.app.nativeui.NativeFlowTest \
    "$package.test/androidx.test.runner.AndroidJUnitRunner" | tee native-flow/results.txt
for image in chat wizard board job group cost device settings; do
    adb exec-out run-as "$package" cat "files/flow-$image.png" > "native-flow/$image.png" || true
done
grep -q 'OK (7 tests)' native-flow/results.txt
python3 - <<'PY'
from pathlib import Path
import struct
images = list(Path("native-flow").glob("*.png"))
assert len(images) == 8
for file in images:
    data = file.read_bytes()
    assert data.startswith(b"\x89PNG") and struct.unpack(">II", data[16:24]) == (1280, 2832), file
PY
