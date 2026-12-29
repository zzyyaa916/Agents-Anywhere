"""Fail the release when an embedded workspace or a browser renderer comes back."""
import sys
import zipfile
from pathlib import Path

source = Path("android/app/src/main")
for file in source.rglob("*"):
    if file.suffix in (".kt", ".java", ".xml"):
        text = file.read_text(encoding="utf8")
        for marker in ("WebView", "WebWorkspace", "ui.screens.", "loadDataWithBaseURL", "evaluateJavascript"):
            if marker in text:
                sys.exit(f"Unexpected UI dependency {marker} in {file}")
with zipfile.ZipFile(sys.argv[1]) as apk:
    for name in apk.namelist():
        if name.startswith(("assets/workspace/", "assets/_next/")) or name.endswith((".html", ".js", ".mjs")):
            sys.exit(f"Unexpected browser asset {name}")
print("Native Android UI guard passed")
