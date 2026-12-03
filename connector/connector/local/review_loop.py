"""Connector-owned, per-round review Git objects and enforced reader ACLs."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from pathlib import Path

from connector.local import worktrees as wt


def base():
    if os.name != "posix":
        raise ValueError("enforced_review_acl_unavailable")
    path = Path("/var/tmp") / f"aa-review-{os.getuid()}"
    if path.is_symlink() or (path.exists() and path.stat().st_uid != os.getuid()):
        raise ValueError("invalid_review_directory_owner")
    path.mkdir(mode=0o700, exist_ok=True)
    return path


def directory(params):
    identifier = params["loopId"]
    if (
        not isinstance(identifier, str)
        or len(identifier) != 40
        or any(c not in "0123456789abcdef" for c in identifier)
    ):
        raise ValueError("invalid_review_identity")
    round = params["round"]
    if type(round) is not int or round < 1:
        raise ValueError("invalid_review_round")
    target = base() / f"{identifier}-{round}"
    if target.is_symlink():
        raise ValueError("review_symlink_refused")
    return target


def git(root, *args, input_bytes=None):
    env = {
        key: value for key, value in os.environ.items() if not key.startswith("GIT_")
    }
    result = subprocess.run(
        [
            "git",
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            f"safe.directory={root}",
            *args,
        ],
        cwd=root,
        env=env,
        capture_output=True,
        input=input_bytes,
        timeout=120,
        check=False,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace")[:2000])
    return result.stdout


def account(runtime):
    import pwd

    if runtime not in {"codex", "claude", "dsh"}:
        raise ValueError("unsupported_review_runtime")
    user = pwd.getpwnam("ai-" + runtime)
    if user.pw_uid == os.getuid():
        raise ValueError("reviewer_must_not_own_review_files")
    return user.pw_name


def acl(path, runtime, permission):
    subprocess.run(
        ["/usr/bin/setfacl", "-m", f"u:{account(runtime)}:{permission}", str(path)],
        check=True,
        capture_output=True,
        timeout=10,
    )


def check_root(root):
    import pwd

    requested = Path(root)
    if not requested.is_absolute() or requested.is_symlink() or ".." in requested.parts:
        raise ValueError("invalid_review_source")
    root = requested.resolve(strict=True)
    for runtime in ["codex", "claude", "dsh"]:
        try:
            home = Path(pwd.getpwnam("ai-" + runtime).pw_dir)
        except KeyError:
            continue
        if root.is_relative_to(home):
            raise ValueError("review_source_must_not_be_in_runtime_account")
    common = Path(git(root, "rev-parse", "--git-common-dir").decode().strip())
    common = (root / common).resolve(strict=True)
    if common.stat().st_uid != os.getuid():
        raise ValueError("review_requires_connector_owned_public_git")
    return root, common


def dispatch(action, params):
    home = base()
    with wt.locked(home):
        target = directory(params)
        if action == "check_source":
            check_root(params["root"])
            return {"valid": True}
        ref = f"refs/aa-review-paused/{target.name}"
        if action in {"freeze", "release_snapshot"}:
            root, _ = check_root(params["root"])
            if action == "release_snapshot":
                git(root, "update-ref", "-d", ref)
                return {"released": True}
            if target.exists() and wt.load(target).get("ready"):
                snapshot = wt.load(target)["result"]["snapshot"]
            else:
                snapshot = wt.snapshot(root)
            git(root, "update-ref", ref, snapshot)
            return {"snapshot": snapshot}
        if action == "apply_repair":
            manifest = wt.load(target)
            root, _ = check_root(manifest["root"])
            expected = manifest["result"]["snapshot"]
            current = wt.snapshot(root)
            if git(root, "rev-parse", current + "^{tree}") != git(
                root, "rev-parse", expected + "^{tree}"
            ):
                raise ValueError("原目录在中断后已变化，需要用户裁决")
            patch = params["patch"].encode()
            if len(patch) > 512000:
                raise ValueError("修复补丁超过上限")
            git(root, "apply", "--check", "--whitespace=nowarn", "-", input_bytes=patch)
            git(root, "apply", "--whitespace=nowarn", "-", input_bytes=patch)
            return {"applied": True}
        if action == "cleanup":
            if not target.exists():
                return {"cleaned": True}
            manifest = wt.load(target)
            if manifest.get("owner") != os.getuid():
                raise ValueError("review_owner_changed")
            reviewer = manifest["reviewer"]
            shutil.rmtree(target)
            # Parent traversal is leased only while this runtime has a live round.
            if not any(
                p.is_dir()
                and (p / "manifest.json").exists()
                and wt.load(p).get("reviewer") == reviewer
                for p in home.iterdir()
            ):
                subprocess.run(
                    ["/usr/bin/setfacl", "-x", f"u:{account(reviewer)}", str(home)],
                    check=True,
                    capture_output=True,
                    timeout=10,
                )
            return {"cleaned": True}
        if action == "prepare":
            reviewer = params["reviewer"]
            account(reviewer)
            root, common = check_root(params["root"])
            if target.exists():
                existing = wt.load(target)
                if existing["reviewer"] != reviewer or existing["root"] != str(root):
                    raise ValueError("review_operation_changed")
                if existing.get("ready"):
                    return existing["result"]
                raise ValueError("review_prepare_interrupted_cleanup_required")
            target.mkdir(mode=0o700)
            wt.save(
                target / "manifest.json",
                {
                    "owner": os.getuid(),
                    "reviewer": reviewer,
                    "root": str(root),
                    "ready": False,
                },
            )
            # Keep the receipt on failure so cleanup can revoke partial grants.
            from connector.local.checkpoints import review_baseline

            if params.get("reviewRound") != params["round"]:
                raise ValueError("review_baseline_round_mismatch")
            archive, original = review_baseline(params)
            snapshot = (
                git(root, "rev-parse", "--verify", ref + "^{commit}").decode().strip()
                if params.get("resumeSnapshot")
                else wt.snapshot(root)
            )
            if params.get("resumeSnapshot") and snapshot != params["resumeSnapshot"]:
                raise ValueError("审核断点不匹配")
            # Copy all history, but grant no ACL on the source repository.
            git(
                target,
                "clone",
                "--bare",
                "--no-local",
                "--no-hardlinks",
                str(common),
                str(target / "repo.git"),
            )
            git(
                target,
                "--git-dir=" + str(target / "repo.git"),
                "fetch",
                str(common),
                snapshot,
            )
            git(
                target,
                "--git-dir=" + str(target / "repo.git"),
                "worktree",
                "add",
                "--detach",
                str(target / "worktree"),
                snapshot,
            )
            git(
                target,
                "--git-dir=" + str(target / "repo.git"),
                "fetch",
                str(archive),
                original,
            )
            workspace = target / "worktree"
            if any(
                row.startswith(b"160000 ")
                for row in git(workspace, "ls-tree", "-r", snapshot).splitlines()
            ):
                raise ValueError("review_submodules_refused")
            for entry in workspace.rglob("*"):
                if entry.is_symlink() or entry.is_junction():
                    raise ValueError("review_snapshot_links_refused")
            diff = git(
                workspace,
                "diff",
                "--no-ext-diff",
                "--no-textconv",
                original,
                snapshot,
            ).decode(errors="replace")
            if len(diff.encode()) > 512000:
                raise ValueError("review_diff_exceeds_512_KiB")
            command = [
                "git",
                "-c",
                f"safe.directory={workspace}",
                "diff",
                "--no-ext-diff",
                "--no-textconv",
                original,
                snapshot,
            ]
            result = {
                "path": str(workspace),
                "snapshot": snapshot,
                "base": original,
                "diff": diff,
                "gitCommand": shlex.join(command),
                "readOnly": True,
            }
            wt.save(
                target / "manifest.json",
                {
                    "owner": os.getuid(),
                    "reviewer": reviewer,
                    "root": str(root),
                    "ready": True,
                    "result": result,
                },
            )
            for entry in [target, *target.rglob("*")]:
                if entry.is_symlink():
                    raise ValueError("review_metadata_links_refused")
                acl(entry, reviewer, "r-x" if entry.is_dir() else "r--")
            acl(home, reviewer, "--x")
            return result
        if action == "verify":
            manifest = wt.load(target)
            root = target / "worktree"
            for issue in params["issues"]:
                name = issue["file"]
                path = root / name
                if (
                    path.is_symlink()
                    or not path.resolve().is_relative_to(root)
                    or not path.is_file()
                ):
                    raise ValueError("issue_file_not_in_snapshot")
                lines = path.read_text(errors="replace").splitlines()
                line = issue["line"]
                if (
                    type(line) is not int
                    or not 1 <= line <= len(lines)
                    or issue["evidence"] not in lines[line - 1]
                ):
                    raise ValueError("issue_evidence_does_not_match_snapshot_line")
            return {"verified": True, "snapshot": manifest["result"]["snapshot"]}
        raise ValueError("unknown_review_action")


def require_reader_workspace(path, runtime):
    """Return True only for a live, immutable courier workspace of this reader."""
    requested = Path(path).resolve()
    home = Path("/var/tmp") / f"aa-review-{os.getuid()}"
    if not requested.is_relative_to(home):
        return False
    target = requested.parent
    with wt.locked(home):
        manifest = wt.load(target)
        if (
            requested != target / "worktree"
            or manifest["reviewer"] != runtime
            or not manifest.get("ready")
        ):
            raise ValueError("review_workspace_not_ready_for_runtime")
    return True
