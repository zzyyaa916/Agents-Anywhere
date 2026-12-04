"""Device skill files: inspect/download only. Installation never runs commands."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import re
import shutil
import stat
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlsplit

import httpx

from connector.core.json_kv import JsonKeyValueStore
from connector.paths import connector_data_dir

NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
MAX_ARCHIVE = 20 * 1024 * 1024
MAX_EXTRACTED = 50 * 1024 * 1024
MAX_FILE = 5 * 1024 * 1024
MAX_SKILL_TEXT = 128 * 1024


def managed_root():
    return connector_data_dir() / "skills"


def roots(runtime):
    native = getattr(runtime, "skill_directories", list)()
    return list(dict.fromkeys([managed_root(), *native]))


def metadata(text, fallback):
    name, description = fallback, ""
    if text.startswith("---\n") and "\n---" in text[4:]:
        header = text[4:].split("\n---", 1)[0]
        for key, value in re.findall(
            r"^(name|description):\s*([^\n]+)", header, re.MULTILINE
        ):
            value = value.strip().strip("\"'")
            if key == "name" and NAME.fullmatch(value):
                name = value
            elif key == "description":
                description = value[:2000]
        block = re.search(
            r"(?m)^description:\s*([>|])[-+]?\s*\n((?:[ \t]+[^\n]*\n?|[ \t]*\n)+)",
            header + "\n",
        )
        if block:
            separator = " " if block[1] == ">" else "\n"
            description = separator.join(
                line.strip() for line in block[2].splitlines()
            ).strip()[:2000]
    return name, description


def installed(runtime):
    result = {}
    for root in roots(runtime):
        if not root.is_dir():
            continue
        # System skills may be nested but are always read-only.
        paths = list(root.glob("*/SKILL.md")) + list(root.glob(".system/*/SKILL.md"))
        for path in sorted(paths):
            try:
                if not path.resolve().is_relative_to(root.resolve()):
                    continue
                if path.stat().st_size > MAX_SKILL_TEXT:
                    continue
                text = path.read_text(encoding="utf-8")
                name, description = metadata(text, path.parent.name)
                if not NAME.fullmatch(name) or name in result:
                    continue
                native = path.parent
                writable = (
                    native.parent.resolve() == root.resolve()
                    and not native.is_symlink()
                    and not path.is_symlink()
                )
                source_file = native / ".aa-source.json"
                source = (
                    json.loads(source_file.read_text()).get("source")
                    if source_file.is_file()
                    else "device"
                )
                result[name] = {
                    "name": name,
                    "description": description,
                    "source": source,
                    "installedAt": datetime.fromtimestamp(
                        path.stat().st_mtime, UTC
                    ).isoformat(),
                    "canDelete": writable,
                    "_path": path,
                }
            except (OSError, ValueError, UnicodeError):
                continue
    return result


def listing(runtime):
    return {
        "skills": [
            {k: v for k, v in s.items() if k != "_path"}
            for s in installed(runtime).values()
        ],
        "capabilities": {
            "list": True,
            "install": True,
            "delete": True,
            "messageSkills": True,
        },
    }


def skill_content(runtime, names):
    if (
        not isinstance(names, list)
        or len(names) > 20
        or any(not isinstance(n, str) or not NAME.fullmatch(n) for n in names)
    ):
        raise ValueError("invalid_skills")
    available = installed(runtime)
    blocks = []
    for name in dict.fromkeys(names):
        if name not in available:
            raise ValueError("skill_not_installed")
        text = available[name]["_path"].read_text(encoding="utf-8")
        if len(text.encode()) > MAX_SKILL_TEXT:
            raise ValueError("skill_too_large")
        blocks.append(
            f"<installed_skill name={json.dumps(name)}>\n{text}\n</installed_skill>"
        )
    if sum(len(b.encode()) for b in blocks) > 256 * 1024:
        raise ValueError("skills_too_large")
    return "\n\n".join(blocks)


def message_content(
    runtime, content, names, *, session_id=None, client_message_id=None
):
    if not names:
        return content
    prefix = skill_content(runtime, names)
    expanded = prefix + "\n\n" + content
    if session_id and getattr(runtime, "host", None):
        record = {"content": content, "skills": list(dict.fromkeys(names))}
        identity = client_message_id or hashlib.sha256(expanded.encode()).hexdigest()
        key = (
            "skill-message/"
            + hashlib.sha256((session_id + ":" + identity).encode()).hexdigest()
        )
        runtime.host.runtime_kv.set(key, record)
    return expanded


def delete_skill(runtime, name):
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError("invalid_skill_name")
    entry = installed(runtime).get(name)
    if entry is None:
        return {"ok": True, "scope": "runtime"}
    if not entry["canDelete"]:
        raise ValueError("skill_read_only")
    path = entry["_path"].parent
    if path.is_symlink() or path.resolve().parent not in {
        p.resolve() for p in roots(runtime)
    }:
        raise ValueError("unsafe_skill_path")
    shared = path.parent.resolve() == managed_root().resolve()
    shutil.rmtree(path)
    return {"ok": True, "scope": "device" if shared else "runtime"}


async def download(client, url):
    data = bytearray()
    async with client.stream("GET", url) as response:
        response.raise_for_status()
        async for chunk in response.aiter_bytes():
            data.extend(chunk)
            if len(data) > MAX_ARCHIVE:
                raise ValueError("skill_archive_too_large")
    return bytes(data)


def archive_files(data):
    archive = zipfile.ZipFile(io.BytesIO(data))
    files = archive.infolist()
    if len(files) > 2000 or sum(f.file_size for f in files) > MAX_EXTRACTED:
        raise ValueError("skill_archive_too_large")
    for entry in files:
        path = PurePosixPath(entry.filename)
        mode = entry.external_attr >> 16
        if (
            path.is_absolute()
            or any(p in {"..", ".git"} or ":" in p for p in path.parts)
            or "." in entry.filename.split("/")
            or "\\" in entry.filename
            or "\x00" in entry.filename
        ):
            raise ValueError("unsafe_skill_archive")
        if (
            stat.S_ISLNK(mode)
            or (stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR))
            or entry.file_size > MAX_FILE
        ):
            raise ValueError("unsafe_skill_archive")
    return archive, files


def install_archive(data, runtime, source, *, directory=None, skill=None):
    archive, files = archive_files(data)
    with archive:
        candidates = []
        for entry in files:
            parts = PurePosixPath(entry.filename).parts
            if entry.is_dir() or not parts or parts[-1] != "SKILL.md":
                continue
            relative = "/".join(parts[1:-1])
            text = archive.read(entry).decode("utf-8")
            if len(text.encode()) > MAX_SKILL_TEXT:
                continue
            name, description = metadata(
                text, PurePosixPath(relative).name or source.rsplit("/", 1)[-1]
            )
            if NAME.fullmatch(name):
                candidates.append(
                    {
                        "name": name,
                        "description": description,
                        "directory": relative,
                        "entry": entry,
                    }
                )
        selected = [
            c
            for c in candidates
            if (directory is None or c["directory"] == directory)
            and (
                skill is None
                or c["name"] == skill
                or PurePosixPath(c["directory"]).name == skill
            )
        ]
        catalog = JsonKeyValueStore(connector_data_dir() / "skill-catalog.json")
        catalog.set(
            source,
            {
                "candidates": [
                    {k: v for k, v in c.items() if k != "entry"} for c in candidates
                ]
            },
        )
        if len(selected) != 1:
            return {
                "status": "selection_required",
                "candidates": [
                    {k: v for k, v in c.items() if k != "entry"}
                    for c in selected or candidates
                ],
            }
        chosen = selected[0]
        if chosen["name"] in installed(runtime):
            raise ValueError("skill_already_installed")
        root = managed_root()
        if root.is_symlink() or root.resolve() != root.absolute():
            raise ValueError("unsafe_skill_directory")
        root.mkdir(parents=True, exist_ok=True)
        target = root / chosen["name"]
        if target.exists() or target.is_symlink():
            raise ValueError("skill_already_installed")
        prefix = str(PurePosixPath(chosen["entry"].filename).parent) + "/"
        with tempfile.TemporaryDirectory(prefix=".install-", dir=root) as temporary:
            staged = Path(temporary) / "skill"
            staged.mkdir()
            for entry in files:
                if not entry.filename.startswith(prefix) or entry.is_dir():
                    continue
                relative = entry.filename[len(prefix) :]
                destination = staged / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(archive.read(entry))
                destination.chmod(0o644)
            (staged / ".aa-source.json").write_text(
                json.dumps({"source": source, "directory": chosen["directory"]})
            )
            staged.rename(target)
        return {
            "status": "installed",
            "skill": {k: v for k, v in chosen.items() if k != "entry"},
        }


async def install(
    runtime, source, *, ref=None, directory=None, skill=None, transport=None
):
    url = urlsplit(source)
    match = re.fullmatch(r"/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", url.path)
    if (
        url.scheme != "https"
        or url.netloc != "github.com"
        or not match
        or url.query
        or url.fragment
    ):
        raise ValueError("invalid_skill_source")
    owner, repo = match.groups()
    if owner in {".", ".."} or repo in {".", ".."}:
        raise ValueError("invalid_skill_source")
    if skill is not None and (not isinstance(skill, str) or not NAME.fullmatch(skill)):
        raise ValueError("invalid_skill_name")
    if directory is not None and (
        not isinstance(directory, str)
        or PurePosixPath(directory).is_absolute()
        or any(p in {"..", "."} for p in directory.split("/"))
    ):
        raise ValueError("invalid_skill_directory")
    async with httpx.AsyncClient(
        transport=transport, timeout=30, follow_redirects=False
    ) as client:
        choices = [(ref or "HEAD", directory)]
        if ref and directory:
            parts = (ref + "/" + directory).split("/")
            if len(parts) > 16:
                raise ValueError("skill_directory_too_deep")
            choices = [
                ("/".join(parts[:n]), "/".join(parts[n:]))
                for n in range(len(parts) - 1, 0, -1)
            ]
        response = None
        for candidate_ref, candidate_dir in choices:
            response = await client.get(
                f"https://api.github.com/repos/{owner}/{repo}/commits/{quote(candidate_ref, safe='')}"
            )
            if response.status_code == 404:
                continue
            response.raise_for_status()
            directory = candidate_dir
            break
        if response is None or response.status_code == 404:
            raise ValueError("github_ref_not_found")
        sha = response.json().get("sha")
        if not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{40}", sha):
            raise ValueError("invalid_github_revision")
        data = await download(
            client, f"https://codeload.github.com/{owner}/{repo}/zip/{sha}"
        )
    return await asyncio.to_thread(
        install_archive, data, runtime, source, directory=directory, skill=skill
    )


async def dispatch(runtime, method, params):
    if method == "skills.list":
        return await asyncio.to_thread(listing, runtime)
    if method == "skills.delete":
        return await asyncio.to_thread(delete_skill, runtime, params.get("name"))
    if method == "skills.install":
        return await install(
            runtime,
            params.get("source", ""),
            ref=params.get("ref"),
            directory=params.get("directory"),
            skill=params.get("skill"),
        )
    if method == "skills.recommendations":
        return await asyncio.to_thread(recommendations, runtime, params)
    raise ValueError("unsupported_skill_method")


def recommendations(runtime, params):
    catalog = JsonKeyValueStore(
        connector_data_dir() / "skill-catalog.json", read_only=True
    ).read_document()["values"]
    existing = installed(runtime)
    project_text = []
    root = Path(params["root"]).resolve() if params.get("root") else None
    if root:
        for name in (
            "package.json",
            "pyproject.toml",
            "Cargo.toml",
            "go.mod",
            "README.md",
            "CHANGELOG.md",
        ):
            path = root / name
            if (
                path.is_file()
                and path.resolve().is_relative_to(root)
                and path.stat().st_size <= 65536
            ):
                try:
                    project_text.append(
                        (name, path.read_text(encoding="utf-8").lower())
                    )
                except (OSError, UnicodeError):
                    continue
    ranked = []
    for source, values in catalog.items():
        for candidate in values.get("candidates", []):
            if candidate["name"] in existing:
                continue
            words = set(
                re.findall(
                    r"[a-z][a-z0-9+#.-]{2,}",
                    (candidate["name"] + " " + candidate["description"]).lower(),
                )
            )
            words -= {
                "the",
                "and",
                "for",
                "with",
                "this",
                "that",
                "from",
                "skill",
                "skills",
                "you",
                "your",
                "use",
                "using",
            }
            hits = [
                (
                    name,
                    sorted(
                        words.intersection(
                            set(re.findall(r"[a-z][a-z0-9+#.-]{2,}", text))
                        )
                    ),
                )
                for name, text in project_text
            ]
            hits = [(name, terms) for name, terms in hits if terms]
            recent = words.intersection(
                set(
                    re.findall(
                        r"[a-z][a-z0-9+#.-]{2,}", params.get("recentTasks", "").lower()
                    )
                )
            )
            habits = words.intersection(
                set(
                    re.findall(
                        r"[a-z][a-z0-9+#.-]{2,}", params.get("habits", "").lower()
                    )
                )
            )
            if not (hits or recent or habits):
                continue
            reason = (
                "项目 " + hits[0][0] + " 包含 " + "、".join(hits[0][1][:3])
                if hits
                else "近期会话任务涉及 " + "、".join(sorted(recent)[:3])
                if recent
                else "已用技能或 MCP 配置涉及 " + "、".join(sorted(habits)[:3])
            )
            ranked.append(
                (
                    (
                        bool(hits),
                        len(recent),
                        len(habits),
                        sum(len(t) for _, t in hits),
                    ),
                    {**candidate, "source": source, "reason": "推荐理由：" + reason},
                )
            )
    ranked.sort(key=lambda row: row[0], reverse=True)
    result = {}
    for _, candidate in ranked:
        result.setdefault(candidate["name"], candidate)
    return {"recommendations": list(result.values())[:5]}
