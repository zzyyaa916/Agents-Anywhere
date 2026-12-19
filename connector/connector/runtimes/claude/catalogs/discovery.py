from __future__ import annotations

import asyncio
import os
from pathlib import Path
from datetime import datetime, timezone
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from connector.logging import logger
from connector.runtimes.claude.domain.session import ClaudeSession
from connector.runtimes.claude.sdk.client import (
    SdkLoader,
    build_sdk_options,
    claude_sdk_environment,
    connect_client,
    disconnect_client,
    load_sdk,
    maybe_await,
)
from connector.runtimes.claude.sdk.settings import (
    create_gateway_settings_file,
    remove_gateway_settings_file,
)

# The CLI list only changes when Claude Code is upgraded or the account changes.
CLAUDE_MODEL_DISCOVERY_TTL_SECONDS = 600.0
CLAUDE_MODEL_DISCOVERY_RETRY_SECONDS = 60.0
CLAUDE_MODEL_DISCOVERY_TIMEOUT_SECONDS = 30.0

Clock = Callable[[], float]


@dataclass(slots=True)
class ClaudeModelDiscovery:
    """Reads the model list Claude Code reports in its initialize response.

    This is the same list the CLI shows in `/model`, so the Web picker follows
    CLI upgrades and account entitlements instead of a hand-maintained table.
    Discovery only performs the control handshake; no prompt is sent.
    """

    config_values: Mapping[str, Any]
    sdk_loader: SdkLoader | None = None
    clock: Clock = time.monotonic
    _models: tuple[dict[str, Any], ...] | None = field(default=None, init=False)
    _expires_at: float = field(default=0.0, init=False)
    stale: bool = field(default=True, init=False)
    fetched_at: str | None = field(default=None, init=False)
    _scope: tuple | None = field(default=None, init=False)
    _attempted: bool = field(default=False, init=False)
    _inflight: asyncio.Task[tuple[dict[str, Any], ...] | None] | None = field(
        default=None,
        init=False,
    )

    @property
    def attempted(self) -> bool:
        return self._attempted

    @property
    def cached_models(self) -> tuple[dict[str, Any], ...]:
        return self._models or ()

    def _credential_stamp(self):
        env = claude_sdk_environment(self.config_values)
        folder = env.get("CLAUDE_CONFIG_DIR") or os.getenv("CLAUDE_CONFIG_DIR") or str(Path.home() / ".claude")
        try:
            info = (Path(folder) / ".credentials.json").stat()
            return (folder, info.st_ino, info.st_mtime_ns, info.st_size)
        except OSError:
            return (folder,)

    async def models(self) -> tuple[dict[str, Any], ...] | None:
        scope = self._credential_stamp()
        if self._scope != scope:
            self._scope = scope
            self._attempted = False
            self._models = self.fetched_at = None
            self.stale = True
            self._inflight = None
        if self._attempted and self.clock() < self._expires_at:
            return self._models
        if self._inflight is None or self._inflight.done():
            self._inflight = asyncio.create_task(self._refresh())
        inflight = self._inflight
        try:
            return await asyncio.shield(inflight)
        finally:
            if self._inflight is inflight and inflight.done():
                self._inflight = None

    async def _refresh(self) -> tuple[dict[str, Any], ...] | None:
        scope = self._scope
        started = self.clock()
        try:
            models = await asyncio.wait_for(
                self._read_models(),
                timeout=CLAUDE_MODEL_DISCOVERY_TIMEOUT_SECONDS,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Claude model discovery failed, using static catalog error={}",
                exc,
            )
            models = None
        if self._scope != scope or scope != self._credential_stamp():
            return None
        self._attempted = True
        self.stale = not bool(models)
        if models:
            self.fetched_at = datetime.now(timezone.utc).isoformat()
            self._models = models
            self._expires_at = self.clock() + CLAUDE_MODEL_DISCOVERY_TTL_SECONDS
            logger.info(
                "Claude model discovery read {} models elapsed_ms={:.1f} models={}",
                len(models),
                (self.clock() - started) * 1000,
                [model["value"] for model in models],
            )
        else:
            # Keep the last good list; retry sooner than a successful read.
            self._expires_at = self.clock() + CLAUDE_MODEL_DISCOVERY_RETRY_SECONDS
        return self._models

    async def _read_models(self) -> tuple[dict[str, Any], ...] | None:
        sdk = load_sdk(self.sdk_loader)
        client_cls = getattr(sdk, "ClaudeSDKClient", None)
        if client_cls is None:
            return None
        settings_path = create_gateway_settings_file(self.config_values)
        try:
            options = build_sdk_options(
                sdk,
                self.config_values,
                ClaudeSession(session_id="claude-model-discovery"),
                settings_path=settings_path,
            )
            client = client_cls(options=options)
            await connect_client(client)
            try:
                get_server_info = getattr(client, "get_server_info", None)
                if not callable(get_server_info):
                    return None
                info = await maybe_await(get_server_info())
            finally:
                await disconnect_client(client)
        finally:
            remove_gateway_settings_file(settings_path)
        return cli_models_from_server_info(info)


def cli_models_from_server_info(info: Any) -> tuple[dict[str, Any], ...] | None:
    if not isinstance(info, Mapping):
        return None
    raw_models = info.get("models")
    if not isinstance(raw_models, list):
        return None
    models: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in raw_models:
        if not isinstance(raw, Mapping):
            continue
        value = raw.get("value")
        if not isinstance(value, str) or not value or value in seen:
            continue
        seen.add(value)
        models.append(dict(raw))
    return tuple(models) or None
