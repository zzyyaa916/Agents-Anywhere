from __future__ import annotations

import hashlib

BUSY_SESSION_STATUSES = frozenset(
    {"waiting", "pending", "running", "stopping", "waiting_approval"}
)


def source_key(
    connector_id: str, runtime_id: str, external_id: str | None
) -> str | None:
    if not external_id:
        return None
    return hashlib.sha256(
        f"{connector_id}\0{runtime_id}\0{external_id}".encode()
    ).hexdigest()


class SessionDeletedError(ValueError):
    """A native source was explicitly removed from the platform."""


class HistoryDeletionConflict(ValueError):
    def __init__(self, session_ids: list[str], code: str = "session_running") -> None:
        self.detail = {
            "code": code,
            "message": "会话正在运行，请先停止"
            if code == "session_running"
            else "自动审核仍在运行或清理中，请先停止审核并等待工作区回收" if code == "review_loop_active"
            else "此原生会话仍被其他会话引用，不能单独删除" if code == "shared_native_history"
            else "会话数量已变化，请重新确认",
            "sessionIds": session_ids,
        }
        super().__init__(self.detail["message"])


class DeviceCleanupIncomplete(RuntimeError):
    """The device did not acknowledge the requested cleanup phase."""


# The named refusals a device cleanup may raise. They are user-facing answers,
# so the Server reports them as a cleanup failure with a fixed message instead
# of an internal error.
CLEANUP_REFUSAL_CODES = frozenset(
    {
        "native_session_in_use",
        "native_history_cleanup_incomplete",
        "cleanup_files_remaining",
        "cleanup_receipt_mismatch",
        "cleanup_directory_replaced",
        "cleanup_symlink_refused",
        "native_history_deletion_unsupported",
        "cleanup_shared_project_path",
        "protected_cleanup_path",
        "cleanup_permission_denied",
    }
)

_REFUSAL_MESSAGES = {
    "native_session_in_use": "设备上的原生会话仍在运行，请先关闭该会话。",
    "native_history_cleanup_incomplete": "原生代理没有确认历史清理完成。",
    "cleanup_files_remaining": "设备仍有文件未清理，检查文件占用后重试。",
    "cleanup_receipt_mismatch": "设备缺少匹配的清理凭据，请核对原设备及 Connector 数据目录。",
    "cleanup_directory_replaced": "目录已经被替换，已停止清理以保护新文件。",
    "cleanup_symlink_refused": "目录包含符号链接，已停止清理。",

    "native_history_deletion_unsupported": "当前运行时尚不支持原生聊天历史删除，无法完成永久删除；重复重试无法解决。",
    "cleanup_shared_project_path": "项目目录与其他项目或会话的工作目录重叠，已阻止删除以保护其他数据。请先检查共享目录关系。",
    "protected_cleanup_path": "此目录包含受保护的数据，不能作为项目目录整体删除。",
    "cleanup_permission_denied": "Connector 没有清理项目目录的权限，请检查工作设备上的目录权限。",
}


def cleanup_failure_message(error: Exception, fallback: str) -> str:
    if isinstance(error, TimeoutError):
        return "清理请求超时，结果待确认。请检查原生代理并重试该设备。"
    if type(error).__name__ == "ConnectorDispatchUnknownError":
        return "设备尚未确认清理结果，请重连后核对任务。"
    if type(error).__name__ in {"ConnectorOfflineError", "ConnectorDispatchNotStartedError"}:
        return "设备连接已断开，请重新连接后重试该设备。"
    messages = _REFUSAL_MESSAGES
    for candidate in (getattr(error, "code", None), getattr(error, "message", None), str(error)):
        if isinstance(candidate, str) and candidate in messages:
            return messages[candidate]
    return fallback
