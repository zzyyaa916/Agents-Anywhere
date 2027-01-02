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
screens=(chat resume board-wait board-run chat-wait chat-run chat-command chat-reply chat-finished chat-balance thinking-first running running-details thinking activity-images activity-stages permission wizard plus skills board pending pending-empty job group quota cost device settings appearance mcp skills-installed admin)
for image in "${screens[@]}"; do
    adb exec-out run-as "$package" cat "files/flow-$image.png" > "native-flow/$image.png" || true
done
grep -q 'OK (14 tests)' native-flow/results.txt
python3 - "${screens[@]}" <<'PY'
from pathlib import Path
import struct, sys
for name in sys.argv[1:]:
    file = Path("native-flow") / f"{name}.png"
    data = file.read_bytes()
    assert data.startswith(b"\x89PNG") and struct.unpack(">II", data[16:24]) == (1280, 2832), file
PY
