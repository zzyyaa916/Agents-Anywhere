from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, ClassVar

BackgroundScheduler = Callable[[Awaitable[Any]], None]
UploadPreparedDownload = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]
StartTerminalRelay = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


class LocalRpcHandler:
    """Routes backend RPC methods to local filesystem, shell, and terminal capabilities."""

    METHODS: ClassVar[set[str]] = {
        "system.info",
        "system.logs",
        "fs.accessInfo",
        "fs.listDirectories",
        "fs.prepareDownload",
        "fs.uploadPreparedDownload",
        "fs.writeFile",
        "fs.readDir",
        "fs.readText",
        "shell.exec",
        "shell.task.start",
        "shell.task.cancel",
        "terminal.create",
        "terminal.write",
        "terminal.resize",
        "terminal.close",
        "terminal.rename",
        "terminal.setPersistent",
        "terminal.list",
        "terminal.release",
        "terminal.snapshot",
        "terminal.relay.connect",
        "project.git.status",
        "project.git.initialize",
        "project.git.settings",
        "project.git.preview",
        "project.git.archive",
        "project.git.ensure",
        "review.prepare",
        "review.verify",
        "review.freeze", "review.apply_repair", "review.release_snapshot",
        "review.cleanup",
        "review.check_source",
        "inline.diff",
        "worktree.prepare",
        "worktree.adopt",
        "worktree.diff",
        "worktree.handoff",
        "worktree.merge",
    }

    def __init__(
        self,
        local_ops: Any,
        upload_prepared_download: UploadPreparedDownload,
        start_terminal_relay: StartTerminalRelay,
        schedule_background: BackgroundScheduler,
    ) -> None:
        self.local_ops = local_ops
        self.upload_prepared_download = upload_prepared_download
        self.start_terminal_relay = start_terminal_relay
        self.schedule_background = schedule_background

    def supports(self, method: str) -> bool:
        return method in self.METHODS

    async def dispatch(self, method: str, params: dict[str, Any]) -> Any:
        if method == "system.logs":
            from connector.local.system_logs import read
            return await asyncio.to_thread(read, params)
        if method == "system.info":
            from connector.local.system_info import collect
            return await asyncio.to_thread(collect)
        if method.startswith("project.git."):
            from connector.local.project_git import dispatch

            return await asyncio.to_thread(dispatch, method.rsplit(".", 1)[1], params)
        if method in {
            "review.prepare",
            "review.verify",
        "review.freeze", "review.apply_repair", "review.release_snapshot",
            "review.cleanup",
            "review.check_source",
        }:
            from connector.local import review_loop

            return await asyncio.to_thread(
                review_loop.dispatch, method.split(".")[1], params
            )
        if method == "inline.diff":
            from connector.local.inline_comments import inspect

            return await asyncio.to_thread(inspect, params)
        if method.startswith("worktree."):
            from connector.local import worktrees

            operation = {
                "worktree.adopt": worktrees.adopt,
                "worktree.prepare": worktrees.prepare,
                "worktree.diff": worktrees.diff,
                "worktree.handoff": worktrees.handoff,
                "worktree.merge": worktrees.merge,
            }[method]
            return await asyncio.to_thread(operation, params)
        if method == "fs.accessInfo":
            from connector.local import secure_fs

            return {"fileAccessAuthorizationV1": secure_fs.SUPPORTED}
        if method == "fs.listDirectories":
            from connector.local.file_ops import list_directories

            return await asyncio.to_thread(list_directories, params)
        if method == "fs.prepareDownload":
            return await self.local_ops.prepare_download(params)
        if method == "fs.uploadPreparedDownload":
            self.schedule_background(self.upload_prepared_download(params))
            return {"transferId": params.get("transferId"), "uploadStarted": True}
        if method == "fs.writeFile":
            return await self.local_ops.write_file(params)
        if method == "fs.readDir":
            return await self.local_ops.read_dir(params)
        if method == "fs.readText":
            return await self.local_ops.read_text(params)
        if method == "shell.exec":
            return await self.local_ops.shell_exec(params)
        if method == "shell.task.start":
            return await self.local_ops.shell_task_start(params)
        if method == "shell.task.cancel":
            return await self.local_ops.shell_task_cancel(params)
        if method == "terminal.create":
            return await self.local_ops.terminal_create(params)
        if method == "terminal.write":
            return await self.local_ops.terminal_write(params)
        if method == "terminal.resize":
            return await self.local_ops.terminal_resize(params)
        if method == "terminal.close":
            return await self.local_ops.terminal_close(params)
        if method == "terminal.rename":
            return await self.local_ops.terminal_rename(params)
        if method == "terminal.setPersistent":
            return await self.local_ops.terminal_set_persistent(params)
        if method == "terminal.list":
            return await self.local_ops.terminal_list(params)
        if method == "terminal.release":
            return await self.local_ops.terminal_release(params)
        if method == "terminal.snapshot":
            return await self.local_ops.terminal_snapshot(params)
        if method == "terminal.relay.connect":
            return await self.start_terminal_relay(params)
        raise ValueError(f"unsupported local method: {method}")
