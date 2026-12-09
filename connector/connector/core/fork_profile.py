"""Explicit Fork isolation; never migrate or copy another profile's credentials."""

from __future__ import annotations

import os
import sys
from pathlib import Path

PROFILE_ENV = "AA_CONNECTOR_PROFILE"
PROTECTED_PROFILE_ENV = frozenset(
    {
        PROFILE_ENV,
        "AA_FORK_RUNTIME_BROKER",
        "HOME",
        "USERPROFILE",
        "CODEX_HOME",
        "CLAUDE_CONFIG_DIR",
        "CLAUDE_SECURESTORAGE_CONFIG_DIR",
    }
)


def system_home() -> Path:
    if sys.platform != "win32":
        import pwd

        return Path(pwd.getpwuid(os.getuid()).pw_dir)
    return Path.home()


def fork_enabled() -> bool:
    value = os.environ.get(PROFILE_ENV, "")
    if value not in {"", "fork"}:
        raise RuntimeError("Unknown Connector profile")
    return value == "fork"


def claude_steering_enabled() -> bool:
    """Opt-in kill switch for Claude mid-turn supplements; off disables the whole path."""
    return os.environ.get("AA_FORK_CLAUDE_STEERING") == "1"


def broker_executable(runtime: str) -> str | None:
    """Keep fixed Unix identities across package upgrades; never fall back."""
    if not fork_enabled():
        return None
    enabled = os.environ.get("AA_FORK_RUNTIME_BROKER") == "1"
    # Local interactive login must use the same broker as the system service.
    if not enabled and system_home() == Path("/home/aa-fork"):
        socket = Path("/run/aa-fork-runtime/launch.sock")
        enabled = socket.is_socket() and socket.stat().st_uid == 0
    if not enabled:
        return None
    if runtime not in {"codex", "claude"}:
        raise ValueError("Unsupported broker runtime")
    path = Path("/opt/agents-anywhere-fork-connector/bin") / runtime
    if not path.is_file() or not os.access(path, os.X_OK):
        raise RuntimeError(f"Missing fixed-identity {runtime} launcher")
    return str(path)


def fork_root(home: Path | None = None) -> Path:
    return (home or system_home()) / ".agents-anywhere-fork"


def native_environment(home: Path | None = None) -> dict[str, str]:
    """Isolated native configuration of the Fork profile.

    Codex is deliberately NOT isolated (user ruling 2026-12-09): the Fork shares
    the official CODEX_HOME so that threads of the official Codex desktop are
    discovered and followed. The former Fork Codex home
    (``~/.agents-anywhere-fork/native/codex``) is left untouched on disk.
    """
    root = fork_root(home) / "native"
    return {
        PROFILE_ENV: "fork",
        "CLAUDE_CONFIG_DIR": str(root / "claude"),
        "CLAUDE_SECURESTORAGE_CONFIG_DIR": str(root / "claude"),
    }


def validate_fork_environment(home: Path | None = None) -> None:
    expected = native_environment(home)
    for key, value in expected.items():
        if os.environ.get(key) != value:
            raise RuntimeError(
                "Fork requires its isolated native configuration directories"
            )
    root = fork_root(home)
    for path in (root, root / "native", root / "native/claude"):
        if path.resolve() != path.absolute():
            raise RuntimeError(
                "Fork native configuration cannot use links or junctions"
            )


def prepare_native_profile(home: Path | None = None) -> dict[str, str]:
    environment = native_environment(home)
    os.environ.update(environment)
    validate_fork_environment(home)
    for path in (fork_root(home), fork_root(home) / "native"):
        path.mkdir(parents=True, mode=0o700, exist_ok=True)
    Path(environment["CLAUDE_CONFIG_DIR"]).mkdir(parents=True, mode=0o700, exist_ok=True)
    return environment


def share_runtime_path(
    path: Path, permission: str, *, runtime: str = "dsh", inherit: bool = False
) -> None:
    """Fixed runtime accounts need explicit access to Connector-owned files."""
    if not fork_enabled() or os.environ.get("AA_FORK_RUNTIME_BROKER") != "1":
        return
    import subprocess

    if path.is_symlink() or path.stat().st_uid != os.getuid():
        raise ValueError(
            "Runtime sharing requires a Connector-owned path without links"
        )
    if runtime not in {"codex", "claude", "dsh"}:
        raise ValueError("Unknown fixed runtime account")
    entries = f"u:ai-{runtime}:{permission}"
    if inherit:
        entries += f",d:u:ai-{runtime}:rwx,d:u:{os.getuid()}:rwx"
    subprocess.run(
        ["/usr/bin/setfacl", "-m", entries, str(path)], check=True, capture_output=True
    )
