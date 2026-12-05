from __future__ import annotations

import asyncio
import inspect
import json
import sys
from collections.abc import Awaitable, Callable
from typing import Any

from loguru import logger

# Loguru calls sinks from whichever thread logged, so a synchronous, thread-safe
# notifier is preferred; a coroutine notifier needs a running loop there.
RpcLogNotifier = Callable[[str, Any], Awaitable[None] | None]
DEFAULT_LOG_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
    "<level>{message}</level>"
)


_LOG_LEVEL = "INFO"


def get_logging_level():
    return _LOG_LEVEL


def set_logging_level(level):
    global _LOG_LEVEL
    if level not in {"DEBUG", "INFO", "WARNING"}:
        raise ValueError("invalid_log_level")
    from connector.core.json_kv import JsonKeyValueStore
    JsonKeyValueStore.default().set("ui.logLevel", {"level": level})
    _LOG_LEVEL = level


def load_logging_level(default_level="INFO"):
    global _LOG_LEVEL
    from connector.core.json_kv import JsonKeyValueStore
    _LOG_LEVEL = default_level
    try:
        saved = JsonKeyValueStore.default(read_only=True).get("ui.logLevel")
    except (OSError, ValueError):
        return
    if saved and saved.get("level") in {"DEBUG", "INFO", "WARNING"}:
        _LOG_LEVEL = saved["level"]


def configure_connector_logging(*, debug: bool = False) -> None:
    load_logging_level("DEBUG" if debug else "INFO")
    level = get_logging_level()
    logger.remove()
    logger.add(sys.stderr, level=level, format=DEFAULT_LOG_FORMAT, diagnose=False)


class RpcLogSink:
    def __init__(self, notifier: RpcLogNotifier) -> None:
        self.notifier = notifier
        self._tasks: set[asyncio.Task[None]] = set()
        self._sink_id: int | None = None

    def install(
        self,
        *,
        level: str = "INFO",
        remove_default_sink: bool = False,
    ) -> RpcLogSink:
        if remove_default_sink:
            logger.remove()
        load_logging_level(level)
        self._sink_id = logger.add(self._write, level="DEBUG", format="{message}", diagnose=False,
                                   filter=lambda record: record["level"].no >= logger.level(get_logging_level()).no and record["extra"].get("meshcall_service") != "aa.local.v2.Logs"
                                   and not record["message"].startswith("RPC call aa.local.v2.Logs."))
        return self

    async def close(self) -> None:
        if self._sink_id is not None:
            logger.remove(self._sink_id)
            self._sink_id = None
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

    def _write(self, message: Any) -> None:
        record = message.record
        payload = {
            "time": _clip(record["time"].isoformat(), 80),
            "level": _clip(record["level"].name, 20),
            "name": _clip(record["name"] or "", 200),
            "message": _clip(record["message"], 16000),
        }
        extra = {key.removeprefix("meshcall_"): value for key, value in record["extra"].items()
                 if key in {"meshcall_service", "meshcall_method", "meshcall_call_id"}}
        if extra:
            payload["details"] = _clip(json.dumps(extra, default=str), 16000)
        exception = record.get("exception")
        if exception is not None:
            payload["exception"] = _clip(exception, 16000)

        result = self.notifier("connector/log", payload)
        if not inspect.isawaitable(result):
            return
        task = asyncio.ensure_future(result)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)


def install_rpc_log_sink(
    notifier: RpcLogNotifier,
    *,
    level: str = "INFO",
    remove_default_sink: bool = False,
) -> RpcLogSink:
    return RpcLogSink(notifier).install(
        level=level,
        remove_default_sink=remove_default_sink,
    )


def _clip(value: Any, limit: int) -> str:
    """Keep records inside the log service's field limits instead of dropping them."""
    text = str(value)
    return text if len(text) <= limit else text[: limit - 1] + "…"
