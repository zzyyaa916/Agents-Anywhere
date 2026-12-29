"""Fail a release that omitted or changed a shared frontend file during packaging."""
import sys
from pathlib import Path
from zipfile import ZipFile


def verify(apk: Path, export: Path):
    if 'data-aa-android="true"' not in (export / "index.html").read_text(encoding="utf-8"):
        raise ValueError("Expected the Android build of the workspace")
    files = {
        "assets/workspace/" + "/".join("p-" + part for part in path.relative_to(export).parts): path
        for path in export.rglob("*") if path.is_file()
    }
    if not any(name.endswith(".js") for name in files) or not any(name.endswith(".css") for name in files):
        raise ValueError("Missing application scripts or styles")
    with ZipFile(apk) as package:
        if {n for n in package.namelist() if n.startswith("assets/workspace/") and not n.endswith("/")} != files.keys():
            raise ValueError("Android package differs from the exported UI inventory")
        for name, path in files.items():
            if package.read(name) != path.read_bytes():
                raise ValueError(f"Asset differs from frontend build: {name}")
    print(f"Verified {len(files)} embedded frontend assets")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
