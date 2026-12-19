from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
import time
from datetime import datetime, timezone

from connector.logging import logger
from connector.runtimes.codex.notifications import CodexNotificationProjector
from connector.runtimes.codex.sdk.runtime_client import (
    CodexModelListResult,
    CodexNotificationMessage,
    CodexRuntimeClient,
)


@dataclass(slots=True)
class CodexRuntimeLifecycle:
    client: CodexRuntimeClient | None
    notifications: CodexNotificationProjector
    started: bool = False
    catalog_scope: tuple | None = None
    refresh_at: float = 0
    fetched_at: str | None = None
    stale: bool = True
    model_list_result: CodexModelListResult | None = None
    on_handled: Callable[[CodexNotificationMessage], Awaitable[None]] | None = None

    async def start(self) -> None:
        if self.started:
            return
        if self.client is not None:
            await self.client.start(self.handle_notification)
            await self.bootstrap()
        self.started = True

    async def stop(self) -> None:
        if self.client is not None:
            await self.client.stop()
        self.started = False
        self.invalidate_catalog()

    def scope(self):
        return (getattr(self.client, "_generation", 0), getattr(self.client, "_account_generation", 0))

    def invalidate_catalog(self):
        self.catalog_scope = None
        self.model_list_result = None
        self.refresh_at = 0
        self.fetched_at = None
        self.stale = True

    async def bootstrap(self) -> None:
        if self.client is None:
            return
        try:
            scope = self.scope()
            if self.catalog_scope != scope:
                self.invalidate_catalog()
            result = await self.client.list_models()
            if scope != self.scope():
                self.invalidate_catalog()
                return
            self.model_list_result = result
            self.catalog_scope = scope
            self.fetched_at = datetime.now(timezone.utc).isoformat()
            self.refresh_at = time.monotonic() + 30
            self.stale = False
        except Exception as exc:  # noqa: BLE001
            if self.catalog_scope != self.scope():
                self.invalidate_catalog()
            self.stale = True
            self.refresh_at = time.monotonic() + 5
            logger.debug("codex bootstrap read failed method=model/list error={}", exc)

    async def handle_notification(self, message: CodexNotificationMessage) -> None:
        await self.notifications.handle(message)
        if self.on_handled is not None:
            await self.on_handled(message)
