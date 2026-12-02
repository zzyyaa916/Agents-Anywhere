"""Persist successful explicit session choices separately from native observations."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from contextlib import asynccontextmanager

from connector.runtime_protocol.host import RuntimeHostClient


class SessionSelectionStore:
    def __init__(self, runtime: str, host: RuntimeHostClient):
        self.runtime = runtime
        self.host = host
        self.lock = asyncio.Lock()
        self.changes: dict[str, asyncio.Lock] = {}

        self.deferred: dict[str, list[Callable[[], Awaitable[None]]]] = {}

    @asynccontextmanager
    async def publishing_after_confirmation(self, session_id: str):
        self.deferred[session_id] = []
        try:
            yield
        finally:
            notifications = self.deferred.pop(session_id)
            for publish in notifications:
                await publish()

    async def bind_external(self, session_id: str, external_id: str | None):
        if external_id:
            key = f"{self.runtime}/selection-owner/{external_id}"
            if await self.host.sync_state_read(key) != {"id": session_id}:
                await self.host.sync_state_write(key, {"id": session_id})

    async def owner(self, session_id: str, external_id: str | None) -> str:
        if external_id:
            record = await self.host.sync_state_read(f"{self.runtime}/selection-owner/{external_id}")
            if record:
                return record["id"]
        return session_id

    @asynccontextmanager
    async def change(self, session_id: str):
        async with self.changes.setdefault(session_id, asyncio.Lock()):
            yield

    async def read(self, session_id: str) -> dict[str, str | None]:
        saved = await self.host.sync_state_read(f"{self.runtime}/session-selections/{session_id}")
        if saved is None:
            return {}
        return self._selections(saved)

    @staticmethod
    def _selections(saved):
        selections = saved.get("selections")
        if not isinstance(selections, Mapping) or any(
            key not in {"model", "permission"} or (value is not None and not isinstance(value, str))
            for key, value in selections.items()
        ):
            raise ValueError("invalid_saved_session_selections")
        return dict(selections)

    async def resolve(self, session_id: str, incoming: Mapping[str, str | None] | None):
        saved = await self.read(session_id)
        if not saved:
            return incoming
        return {**saved, **dict(incoming or {})}

    async def for_turn(self, session_id: str, reported: Mapping[str, str | None] | None):
        # A Server snapshot is not a user confirmation. Without a durable pin the
        # caller must stop and ask the user to choose explicitly.
        _ = reported
        return await self.read(session_id)

    async def observation(self, session_id, reported, metadata):
        metadata = dict(metadata or {})
        key = f"{self.runtime}/session-selections/{session_id}"
        async with self.lock:
            record = await self.host.sync_state_read(key) or {}
            saved = self._selections(record) if record else {}
            merged = {**saved, **dict(reported or {})}
            model = saved.get("model")
            if model and not record.get("modelSelectionRequired"):
                merged["model"] = model
                mismatch = record.get("modelSelectionMismatch", False)
                if isinstance((reported or {}).get("model"), str):
                    mismatch = reported["model"] != model
                if mismatch != record.get("modelSelectionMismatch", False):
                    await self.host.sync_state_write(key, {**record, "modelSelectionMismatch": mismatch})
                metadata["modelSelectionMismatch"] = mismatch
            else:
                merged.pop("model", None)
            if "permission" in saved and merged.get("permission") is None:
                merged["permission"] = saved["permission"]
            return (merged if merged or reported is not None or saved else None), metadata

    async def model_is_confirmed(self, session_id: str) -> bool:
        saved = await self.read(session_id)
        record = await self.host.sync_state_read(f"{self.runtime}/session-selections/{session_id}")
        return bool(isinstance(saved.get("model"), str) and saved["model"].strip() and not (record or {}).get("modelSelectionRequired"))

    async def require_reselection(self, session_id: str) -> None:
        async with self.lock:
            saved = await self.read(session_id)
            await self.host.sync_state_write(
                f"{self.runtime}/session-selections/{session_id}",
                {"selections": saved, "modelSelectionRequired": True},
            )

    async def remember(self, session_id: str, incoming: Mapping[str, str | None] | None) -> None:
        explicit = {key: value for key, value in (incoming or {}).items() if key in {"model", "permission"}}
        if not explicit:
            return
        # A missing/blank model is never a request to clear the pin back to the runtime default.
        if "model" in explicit and (not isinstance(explicit["model"], str) or not explicit["model"].strip()):
            explicit.pop("model", None)
        if not explicit:
            return
        async with self.lock:
            saved = await self.read(session_id)
            record = await self.host.sync_state_read(f"{self.runtime}/session-selections/{session_id}")
            blocked = bool((record or {}).get("modelSelectionRequired"))
            updated = {**saved, **explicit}
            required = blocked and "model" not in explicit
            if "model" in explicit:
                required = False
            if updated != saved or required != blocked or ("model" in explicit and (record or {}).get("modelSelectionMismatch")):
                await self.host.sync_state_write(
                    f"{self.runtime}/session-selections/{session_id}",
                    {**(record or {}), "selections": updated, "modelSelectionRequired": required,
                     **({"modelSelectionMismatch": False} if "model" in explicit else {})},
                )
