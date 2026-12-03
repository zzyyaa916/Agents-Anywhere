"""Read-only diff anchors. Only the temporary index and Git object store are written."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

MAX_BYTES = 64 * 1024 * 1024
MAX_DIFF = 512_000
OID = re.compile(r"[a-f0-9]{40}|[a-f0-9]{64}")
HUNK = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def run(root, *args, index=None):
    env = {
        key: value for key, value in os.environ.items() if not key.startswith("GIT_")
    }
    env["GIT_OPTIONAL_LOCKS"] = "0"
    if index:
        env["GIT_INDEX_FILE"] = str(index)
    result = subprocess.run(
        [
            "git",
            "-c",
            "core.hooksPath=" + os.devnull,
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.quotePath=false",
            "-c",
            "diff.external=",
            *args,
        ],
        cwd=root,
        env=env,
        capture_output=True,
        timeout=60,
        check=False,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace")[:1500])
    return result.stdout


def relative(value):
    path = PurePosixPath(value)
    if (
        not value
        or path.is_absolute()
        or ".." in path.parts
        or "\\" in value
        or ".git" in path.parts
    ):
        raise ValueError("Invalid diff path")
    return value


def anchors(path, patch, base):
    old = new = None
    result = []
    for text in patch.split("\n"):
        text = text.removesuffix("\r")
        match = HUNK.match(text)
        if match:
            old, new = int(match[1]), int(match[2])
        elif old is not None:
            if text.startswith(("+", "-")):
                original = text[1:]
                result.append(
                    {
                        "path": path,
                        "side": "new" if text[0] == "+" else "old",
                        "line": new if text[0] == "+" else old,
                        "originalLine": original,
                        "fingerprint": hashlib.sha256(original.encode()).hexdigest(),
                        "base": base,
                    }
                )
            if text.startswith((" ", "-")):
                old += 1
            if text.startswith((" ", "+")):
                new += 1
    return result


def inspect(params):
    requested = Path(params["root"]).expanduser().absolute()
    if any(path.is_symlink() for path in (requested, *requested.parents)):
        raise ValueError("Symbolic workspace paths are not supported")
    root = requested.resolve(strict=True)
    empty = {
        "available": False,
        "reason": "没有可评论的文本差异",
        "base": None,
        "files": [],
    }
    try:
        top = Path(
            os.fsdecode(run(root, "rev-parse", "--show-toplevel")).strip()
        ).resolve()
    except ValueError:
        return {**empty, "reason": "普通文件夹没有 Git diff"}
    if top != root:
        raise ValueError("Select the repository/worktree root")
    base = params.get("base") or run(root, "rev-parse", "HEAD").decode().strip()
    if not isinstance(base, str) or not OID.fullmatch(base):
        raise ValueError("Invalid diff baseline")
    run(root, "cat-file", "-e", base + "^{tree}")
    names = set(run(root, "ls-files", "-co", "--exclude-standard", "-z").split(b"\0"))
    total = 0
    for name in names - {b""}:
        path = root / relative(os.fsdecode(name))
        # Check parent components as well, before Git reads them.
        if any(p.is_symlink() for p in (path, *path.parents) if p != root.parent):
            raise ValueError("Symbolic diff targets are not supported")
        if path.is_file():
            total += path.stat().st_size
        if total > MAX_BYTES:
            raise ValueError("Diff snapshot exceeds 64 MiB")
    with tempfile.TemporaryDirectory(prefix="aa-inline-index-") as temp:
        index = Path(temp) / "index"
        run(root, "read-tree", "HEAD", index=index)
        run(root, "add", "-A", "--", ".", index=index)
        tree = run(root, "write-tree", index=index).decode().strip()
    if any(
        row.startswith(b"160000 ")
        for row in run(root, "ls-tree", "-r", tree).splitlines()
    ):
        raise ValueError("Nested repositories are not supported")
    changed = run(
        root,
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
        "--name-only",
        "-z",
        base,
        tree,
    )
    files = []
    size = 0
    for name in changed.split(b"\0"):
        if not name:
            continue
        path = relative(name.decode("utf-8"))
        data = run(
            root,
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-renames",
            "--no-color",
            "--unified=3",
            base,
            tree,
            "--",
            path,
        )
        size += len(data)
        if size > MAX_DIFF:
            raise ValueError("Diff exceeds 512 KiB; narrow the changes first")
        try:
            patch = data.decode("utf-8")
        except UnicodeDecodeError:
            patch = "二进制或非 UTF-8 文件：无法行内评论"
        lines = anchors(path, patch, base)
        iterator = iter(lines)
        active = False
        rows = []
        for text in patch.split("\n"):
            if HUNK.match(text):
                active = True
            point = next(iterator) if active and text.startswith(("+", "-")) else None
            rows.append({"text": text, "anchor": point})
        files.append({"path": path, "patch": patch, "lines": lines, "rows": rows})
    available = any(file["lines"] for file in files)
    return {
        "available": available,
        "reason": None if available else empty["reason"],
        "base": base,
        "files": files,
    }
