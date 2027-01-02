from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import replace
from typing import Any
from uuid import uuid4

import httpx
from websockets.exceptions import ConnectionClosed

from connector.core.fork_profile import broker_executable
from connector.logging import logger
from connector.quota_errors import is_usage_limit
from connector.runtime_protocol import (
    RuntimeAttachmentContent,
    RuntimeCapabilitySet,
    RuntimeModelCatalog,
    RuntimePermissionCatalog,
    RuntimeStatus,
    RuntimeTimelineItem,
    SessionNotice,
    SessionSourceObservation,
)
from connector.runtime_protocol.errors import RuntimeNoticePublishError
from connector.runtime_protocol.execution_lifecycle import ExecutionLifecycleReporter
from connector.runtime_protocol.host import RuntimeHostClient, UploadProgress
from connector.server.errors import ConnectorIngestClosedError, ConnectorNetworkError
from connector.server.runtime_rpc_payloads import (
    DeferredServerPayload,
    capability_set_payload,
    model_catalog_payload,
    permission_catalog_payload,
    server_payload_without_turn_data,
    session_notice_payload,
    session_source_observation_payload,
)
from connector.server.runtime_storage import RuntimeStorageManager
from connector.server.sync_state import (
    JsonSyncStateStore,
    RuntimeSyncState,
    SyncStateStore,
)

BackendNotifier = Callable[[str, dict[str, Any]], Awaitable[None]]
AttachmentDownloader = Callable[[str, str], Awaitable[tuple[bytes, str, str]]]


class ConnectorRuntimeHost(RuntimeHostClient):
    """Map Agent Runtime Protocol host calls onto current connector notifications."""

    @property
    def supports_sync_state(self) -> bool:
        return self._sync_state_store is not None

    def __init__(
        self,
        connector_id: str,
        notifier: BackendNotifier,
        attachment_downloader: AttachmentDownloader,
        sync_state_store: SyncStateStore | None = None,
        ingest_notifications: Callable[..., Awaitable[None]] | None = None,
        *,
        ingest_snapshot: Callable[..., Awaitable[None]] | None = None,
        defer_payload_projection: bool = False,
    ) -> None:
        self._connector_id = connector_id
        self._notifier = notifier
        self.execution_lifecycle = ExecutionLifecycleReporter(self._notify_server)
        self._attachment_downloader = attachment_downloader
        self._sync_state_store = sync_state_store
        self._memory_sync_state: dict[str, Mapping[str, Any]] = {}
        self._ingest_notifications = ingest_notifications
        self._ingest_snapshot = ingest_snapshot
        self._defer_payload_projection = defer_payload_projection
        self._runtime_storage = RuntimeStorageManager(sync_state_store) if isinstance(sync_state_store, JsonSyncStateStore) else None
        self._runtime_kv = None
        self._turn_timings = {}
        self._bound_runtime_id = "claude"
        self._account_usage_kv = None
        self._claude_identity_cache = {}
        self._claude_identity_lock = asyncio.Lock()
        self._claude_usage_event_failures = 0

    async def prepare_runtime_host(self, runtime_id: str) -> ConnectorRuntimeHost:
        if self._runtime_storage is None:
            bound = copy.copy(self)
            bound._bound_runtime_id = runtime_id
            return bound
        state, kv = await asyncio.to_thread(self._runtime_storage.prepare, self.connector_id, runtime_id)
        _ = self.account_usage_kv
        bound = copy.copy(self)
        bound._bound_runtime_id = runtime_id
        bound._sync_state_store = state
        bound._runtime_kv = kv
        return bound

    @property
    def runtime_kv(self):
        return self._runtime_kv if self._runtime_kv is not None else super().runtime_kv

    @property
    def account_usage_kv(self):
        if self._account_usage_kv is None:
            self._account_usage_kv = super().runtime_kv
        return self._account_usage_kv

    async def _claude_identity(self, collector):
        if not broker_executable("claude"):
            return await asyncio.to_thread(collector.claude_identity)
        # Copies bound to runtime instances share this cache and lock.
        async with self._claude_identity_lock:
            if time.monotonic() >= self._claude_identity_cache.get("expires", 0):
                try:
                    value = await asyncio.to_thread(collector.claude_identity)
                except Exception as exc:  # noqa: BLE001 -- optional identity failures are throttled too
                    value = exc
                self._claude_identity_cache.update(value=value, expires=time.monotonic() + 60)
            value = self._claude_identity_cache["value"]
            if isinstance(value, Exception):
                raise value
            return value

    async def claude_usage_observer(self):
        from connector.account_usage import LocalAccountUsage, window
        collector = LocalAccountUsage(self.account_usage_kv)
        account_key = None
        for attempt in range(2):
            try:
                account_key = (await self._claude_identity(collector))["account_key"]
                break
            except Exception as exc:  # noqa: BLE001 -- optional usage must not prevent the task
                if attempt == 0:
                    # The identity helper caches a failure for 60s; a creation
                    # retry must not simply read that cached exception back.
                    self._claude_identity_cache.clear()
                    await asyncio.sleep(0.25)
                    continue
                logger.warning(
                    "claude usage observer unavailable error={} attempts={}",
                    type(exc).__name__,
                    attempt + 1,
                )
                return None
        if account_key is None:
            return None
        async def observe(kind, utilization, resets_at):
            try:
                info = await self._claude_identity(collector)
            except Exception:  # noqa: BLE001 -- a failed identity check discards metadata
                return
            collector.observe_claude_window(account_key, kind, utilization, resets_at, current_identity=info)
            if info.get("account_key") != account_key or kind not in {"five_hour", "seven_day"}:
                return
            try:
                if isinstance(utilization, bool) or not isinstance(utilization, (int, float)) or not 0 <= utilization <= 1:
                    return
                value = window(kind, utilization * 100, resets_at, 300 if kind == "five_hour" else 10080)
                wire = {"kind": value["kind"], "usedPercent": value["used_percent"], "remainingPercent": value["remaining_percent"],
                        "resetsAt": value["resets_at"], "windowDurationMins": value["window_duration_mins"]}
                await self._notify_server("accountUsage.event", {"runtimeId": self._bound_runtime_id, "accountKey": account_key,
                    "eventId": uuid4().hex, "windows": [wire]})
            except Exception as exc:  # noqa: BLE001 -- metadata failures must not fail tasks
                self._claude_usage_event_failures += 1
                logger.warning(
                    "claude usage event push failed count={} error={}",
                    self._claude_usage_event_failures,
                    type(exc).__name__,
                )
        return observe

    def flush_runtime_storage(self) -> bool:
        return self._runtime_storage.flush() if self._runtime_storage is not None else False

    async def publish_runtime_snapshot(
        self, runtime: str, session_id: str, meta: dict[str, Any], items: Iterable[dict[str, Any]],
        *, runtime_id: str | None = None, on_progress: UploadProgress | None = None, ordered: bool = True,
    ) -> None:
        if self._ingest_snapshot is None:
            raise RuntimeError("Snapshot ingestion is unavailable")
        kwargs = {} if ordered else {"ordered": False}
        await self._ingest_snapshot(runtime, runtime_id or runtime, session_id, meta, items, on_progress=on_progress, **kwargs)

    async def publish_runtime_notifications(
        self, runtime: str, notifications: list[dict[str, Any]], *, runtime_id: str | None = None,
        on_progress: UploadProgress | None = None,
    ) -> None:
        if self._ingest_notifications is None:
            raise RuntimeError("Synchronous notification ingestion is unavailable")
        allowed = {"session.meta.upsert", "session.source.updated", "session.state.updated",
                   "session.turnEnded", "session.inventory.begin", "session.inventory.complete",
                   "timeline.sync", "timeline.itemUpsert", "notice.upsert", "runtime.capability.updated"}
        bound = []
        for notice in notifications:
            if notice.get("method") not in allowed or not isinstance(notice.get("params"), dict):
                raise ValueError("Invalid runtime notification")
            params = {**notice["params"], "runtime": runtime, "runtimeId": runtime_id or runtime}
            bound.append({"method": notice["method"], "params": server_payload_without_turn_data(params)})
        kwargs = {"on_progress": on_progress} if on_progress is not None else {}
        await self._ingest_notifications(bound, **kwargs)

    @property
    def connector_id(self) -> str:
        return self._connector_id

    async def publish_goal(self, snapshot: dict, durable: bool = False) -> None:
        if durable:
            if self._ingest_notifications is None:
                raise RuntimeError("Durable goal ingestion is unavailable")
            await self._ingest_notifications(
                [{"method": "session.goal.updated", "params": snapshot}]
            )
        else:
            await self._notify_server("session.goal.updated", snapshot)

    async def publish_planning(self, snapshot: dict, durable: bool = False) -> None:
        notification = {"method": "session.planning.updated", "params": snapshot}
        if durable:
            if self._ingest_notifications is None:
                raise RuntimeError("Durable plan ingestion is unavailable")
            await self._ingest_notifications([notification])
        else:
            await self._notify_server(notification["method"], snapshot)

    async def session_meta_upsert(
        self,
        session_id: str,
        runtime: str,
        external_session_id: str | None = None,
        title: str | None = None,
        cwd: str | None = None,
        ordering_time: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> None:
        instance_metadata = dict(metadata or {})
        payload: dict[str, Any] = {
            "sessionId": session_id,
            "runtime": runtime,
            "runtimeId": _runtime_id_from_metadata(instance_metadata),
            "externalSessionId": external_session_id,
            "title": title,
            "cwd": cwd,
            "lastActivityAt": ordering_time,
            "metadata": instance_metadata,
        }
        await self._notify_server("session.meta.upsert", _drop_none(payload))

    async def session_state_update(
        self,
        session_id: str,
        runtime: str,
        status: RuntimeStatus | None = None,
        selections: Mapping[str, str | None] | None = None,
        external_session_id: str | None = None,
        status_reason: str | None = None,
        error: Mapping[str, Any] | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> None:
        selection_values = dict(selections or {})
        instance_metadata = dict(metadata or {})
        timing_key = (_runtime_id_from_metadata(instance_metadata) or runtime, session_id)
        timing = self._turn_timings.get(timing_key)
        native_turn = instance_metadata.get("turnId") or instance_metadata.get("turn_id")
        if status == "error" and is_usage_limit(runtime, error):
            instance_metadata["quotaLimited"] = True
            status_reason = "usage_limit"

        if status == "error" and runtime == "dsh" and error and error.get("code") == "ACCOUNT_QUOTA":
            instance_metadata["balanceLimited"] = True
            status_reason = "balance_insufficient"
        interrupted = status == "error" and (
            instance_metadata.get("quotaLimited") is True or instance_metadata.get("balanceLimited") is True
        )
        if timing and status != "running" and not self._matches_timing(timing, external_session_id, native_turn):
            timing = None
        if status == "running" and (timing is None or timing.get("completedAt") is not None
            or (external_session_id is not None and timing.get("externalSessionId") is not None
                and timing["externalSessionId"] != external_session_id)
            or (native_turn is not None and timing.get("turnId") is not None and timing["turnId"] != native_turn)):
            timing = {"id": "timing_" + uuid4().hex, "startedAt": int(time.time() * 1000),
                "completedAt": None, "externalSessionId": external_session_id,
                "turnId": native_turn}
            if len(self._turn_timings) >= 4096:
                self._turn_timings.pop(next(iter(self._turn_timings)))
            self._turn_timings[timing_key] = timing
            await self._publish_turn_timing(session_id, runtime, timing_key[0], timing)
        if timing:
            if timing.get("externalSessionId") is None and external_session_id is not None:
                timing["externalSessionId"] = external_session_id
            if timing.get("turnId") is None and native_turn is not None:
                timing["turnId"] = native_turn
            if interrupted and timing["completedAt"] is None:
                await self._finish_timing(session_id, runtime, timing_key[0], timing, interrupted=True)
            instance_metadata.update(turnStartedAt=timing["startedAt"], turnCompletedAt=timing["completedAt"])
        payload: dict[str, Any] = {
            "sessionId": session_id,
            "runtime": runtime,
            "runtimeId": _runtime_id_from_metadata(instance_metadata),
            "externalSessionId": external_session_id,
            "status": status,
            "statusReason": status_reason,
            "error": dict(error) if error is not None else None,
            "selections": selection_values,
            "metadata": instance_metadata,
        }
        await self._notify_server("session.state.updated", _drop_none(payload))

    async def session_source_update(
        self,
        observation: SessionSourceObservation,
    ) -> None:
        await self._notify_server(
            "session.source.updated",
            _drop_none(session_source_observation_payload(observation)),
        )

    async def session_turn_ended(
        self,
        session_id: str,
        runtime: str,
        external_session_id: str | None = None,
        turn_id: str | None = None,
        outcome: str = "completed",
        metadata: Mapping[str, Any] | None = None,
    ) -> None:
        instance_metadata = dict(metadata or {})
        runtime_id = _runtime_id_from_metadata(instance_metadata) or runtime
        timing = self._turn_timings.get((runtime_id, session_id))
        if timing and timing["completedAt"] is None and self._matches_timing(timing, external_session_id, turn_id):
            timing["turnId"] = turn_id or timing.get("turnId")
            await self._finish_timing(session_id, runtime, runtime_id, timing, interrupted=outcome == "failed")
            instance_metadata.update(startedAt=timing["startedAt"], completedAt=timing["completedAt"],
                timestampSource="connector_observed")
        payload: dict[str, Any] = {
            "sessionId": session_id,
            "runtime": runtime,
            "runtimeId": _runtime_id_from_metadata(instance_metadata),
            "externalSessionId": external_session_id,
            "turnId": turn_id,
            "outcome": outcome,
            "metadata": instance_metadata,
        }
        await self._notify_server("session.turnEnded", _drop_none(payload))

    @staticmethod
    def _matches_timing(timing, external_session_id, turn_id):
        return all(value is None or timing.get(key) in (None, value)
                   for key, value in (("externalSessionId", external_session_id), ("turnId", turn_id)))

    async def _finish_timing(self, session_id, runtime, runtime_id, timing, *, interrupted):
        # Some providers send only the quota error, others also send turnEnded.
        timing["completedAt"] = max(timing["startedAt"], int(time.time() * 1000))
        timing["interrupted"] = interrupted
        await self._publish_turn_timing(session_id, runtime, runtime_id, timing)

    async def _publish_turn_timing(self, session_id, runtime, runtime_id, timing):
        content = {"kind": "turn_timing", "text": "本轮用时", "turnId": timing.get("turnId"),
            "startedAt": timing["startedAt"], "completedAt": timing["completedAt"],
            "timestampSource": "connector_observed"}
        if timing.get("interrupted"):
            content["interrupted"] = True
        await self.timeline_item_upsert(RuntimeTimelineItem(
            id=timing["id"], session_id=session_id, type="system", role="system", status="done",
            order_seq=0, content=content, content_hash=hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest(),
            revision=2 if timing["completedAt"] is not None else 1,
            source={"runtime": runtime, "runtimeId": runtime_id, "itemType": "turn_timing"},
        ))

    async def runtime_capabilities_update(
        self,
        capabilities: RuntimeCapabilitySet,
    ) -> None:
        """Publish runtime-scoped capability facts to the connector transport.

        Side effects:
        - sends `runtime.capability.updated` through the backend notifier
        """

        await self._notify_server(
            "runtime.capability.updated",
            capability_set_payload(capabilities),
        )

    async def session_capabilities_update(
        self,
        capabilities: RuntimeCapabilitySet,
    ) -> None:
        """Publish session-scoped capability facts to the connector transport.

        Side effects:
        - sends `runtime.capability.updated` through the backend notifier
        """

        await self._notify_server(
            "runtime.capability.updated",
            capability_set_payload(capabilities),
        )

    async def model_catalog_update(
        self,
        catalog: RuntimeModelCatalog,
    ) -> None:
        """Publish the latest runtime model catalog to the platform.

        Side effects:
        - sends `runtime.catalog.updated` through the backend notifier
        """

        await self._notify_server(
            "runtime.catalog.updated",
            {
                "runtime": catalog.runtime,
                "runtimeId": catalog.runtime_id or catalog.runtime,
                "catalogType": "model",
                "catalog": model_catalog_payload(catalog),
            },
        )

    async def permission_catalog_update(
        self,
        catalog: RuntimePermissionCatalog,
    ) -> None:
        """Publish the latest runtime permission catalog to the platform.

        Side effects:
        - sends `runtime.catalog.updated` through the backend notifier
        """

        await self._notify_server(
            "runtime.catalog.updated",
            {
                "runtime": catalog.runtime,
                "runtimeId": catalog.runtime_id or catalog.runtime,
                "catalogType": "permission",
                "catalog": permission_catalog_payload(catalog),
            },
        )

    async def timeline_sync(
        self,
        session_id: str,
        runtime: str,
        items: tuple[RuntimeTimelineItem, ...],
        external_session_id: str | None = None,
        complete: bool = False,
        metadata: Mapping[str, Any] | None = None,
    ) -> None:
        instance_metadata = dict(metadata or {})
        server_items = tuple(
            item for item in items if item.type not in {"turn.start", "turn.end"}
        )
        payload: dict[str, Any] = {
            "sessionId": session_id,
            "runtime": runtime,
            "runtimeId": _runtime_id_from_metadata(instance_metadata),
            "externalSessionId": external_session_id,
            "items": [_timeline_item_payload(self._skill_display_item(item)) for item in server_items],
            "complete": complete,
            "metadata": instance_metadata,
        }
        started_at = time.monotonic()
        await self._notify_server("timeline.sync", _drop_none(payload))
        elapsed_ms = (time.monotonic() - started_at) * 1000
        if elapsed_ms >= 250 or len(server_items) >= 100:
            logger.info(
                "runtime host timeline sync notified runtime={} session_id={} items={} complete={} elapsed_ms={:.1f}",
                runtime,
                session_id,
                len(server_items),
                complete,
                elapsed_ms,
            )

    async def timeline_item_upsert(
        self,
        item: RuntimeTimelineItem,
    ) -> None:
        if item.type in {"turn.start", "turn.end"}:
            return
        item = self._skill_display_item(item)
        source = item.source
        runtime_id = source.get("runtimeId")
        await self._notify_server(
            "timeline.itemUpsert",
            _drop_none(
                {
                    "sessionId": item.session_id,
                    "runtime": source.get("runtime")
                    if runtime_id is not None
                    else None,
                    "runtimeId": runtime_id,
                    "item": _timeline_item_payload(item),
                }
            ),
        )

    def _skill_display_item(self, item):
        text = item.content.get("text")
        if item.role != "user" or not isinstance(text, str) or not text.startswith("<installed_skill "):
            return item
        identity = item.source.get("clientMessageId") or hashlib.sha256(text.encode()).hexdigest()
        key = "skill-message/" + hashlib.sha256((item.session_id + ":" + identity).encode()).hexdigest()
        record = self.runtime_kv.get(key)
        if not record:
            return item
        content = {**item.content, "text": record["content"],
            "metadata": {**(item.content.get("metadata") or {}), "skills": record["skills"]}}
        return replace(item, content=content, content_hash=hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest())

    async def notice_upsert(
        self,
        notice: SessionNotice,
    ) -> None:
        payload = session_notice_payload(notice)
        try:
            await self._notify_server("notice.upsert", payload)
        except (
            ConnectionError,
            TimeoutError,
            httpx.NetworkError,
            httpx.TimeoutException,
            httpx.RemoteProtocolError,
            ConnectionClosed,
            ConnectorNetworkError,
            ConnectorIngestClosedError,
        ) as exc:
            raise RuntimeNoticePublishError(
                f"could not publish notice {notice.notice_id}"
            ) from exc

    async def runtime_error(
        self,
        runtime: str,
        code: str,
        message: str,
        session_id: str | None = None,
        external_session_id: str | None = None,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        instance_details = dict(details or {})
        await self._notify_server(
            "runtime.error",
            _drop_none(
                {
                    "runtime": runtime,
                    "runtimeId": _runtime_id_from_metadata(instance_details),
                    "code": code,
                    "message": message,
                    "sessionId": session_id,
                    "externalSessionId": external_session_id,
                    "details": instance_details,
                }
            ),
        )

    async def _notify_server(self, method: str, payload: Mapping[str, Any]) -> None:
        """Send a notification after enforcing the Server session-only boundary."""

        if method == "session.turnEnded":
            server_payload = dict(payload)
        elif self._defer_payload_projection:
            server_payload = DeferredServerPayload(payload)
        else:
            server_payload = server_payload_without_turn_data(payload)
        await self._notifier(method, server_payload)

    async def attachment_download(
        self,
        session_id: str,
        file_id: str,
    ) -> RuntimeAttachmentContent:
        content, name, media_type = await self._attachment_downloader(
            session_id, file_id
        )
        return RuntimeAttachmentContent(
            file_id=file_id,
            name=name,
            media_type=media_type,
            content=content,
        )

    async def sync_state_read(
        self,
        key: str,
    ) -> Mapping[str, Any] | None:
        if self._sync_state_store is None:
            return self._memory_sync_state.get(key)
        state = self._sync_state_store.get(*self._sync_state_key(key))
        return _sync_state_value(state)

    async def sync_state_write(
        self,
        key: str,
        value: Mapping[str, Any],
    ) -> None:
        if self._sync_state_store is None:
            self._memory_sync_state[key] = dict(value)
            return
        runtime, connector_id, state_key = self._sync_state_key(key)
        self._sync_state_store.set(
            runtime,
            connector_id,
            state_key,
            cursor=dict(value),
            metadata={"key": key},
        )

    async def sync_state_delete(
        self,
        key: str,
    ) -> None:
        if self._sync_state_store is None:
            self._memory_sync_state.pop(key, None)
            return
        self._sync_state_store.delete(*self._sync_state_key(key))

    def _sync_state_key(self, key: str) -> tuple[str, str, str]:
        runtime, separator, _rest = key.partition("/")
        if not separator or not runtime:
            raise ValueError(
                "sync state key must be runtime-namespaced, e.g. codex/history/cursor/{id}"
            )
        return runtime, self._connector_id, key


def _timeline_item_payload(item: RuntimeTimelineItem) -> dict[str, Any]:
    return _drop_none(
        {
            "id": item.id,
            "sessionId": item.session_id,
            "type": item.type,
            "status": item.status,
            "role": item.role,
            "content": dict(item.content),
            "source": _timeline_source_payload(item),
            "orderSeq": item.order_seq,
            "revision": item.revision,
            "contentHash": item.content_hash,
        }
    )


def _timeline_source_payload(item: RuntimeTimelineItem) -> dict[str, Any]:
    source = dict(item.source)
    return _drop_none(
        {
            "runtime": source.get("runtime"),
            "runtimeType": source.get("runtimeType"),
            "runtimeId": source.get("runtimeId"),
            "sessionId": source.get("sessionId") or source.get("threadId"),
            "itemId": source.get("itemId") or item.id,
            "itemType": source.get("itemType") or source.get("rawType"),
            "event": source.get("event"),
            "derivedKey": source.get("derivedKey"),
            "clientMessageId": source.get("clientMessageId"),
        }
    )


def _drop_none(payload: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in payload.items() if value is not None}


def _sync_state_value(state: RuntimeSyncState | None) -> Mapping[str, Any] | None:
    if state is None:
        return None
    return state.cursor


def _runtime_id_from_metadata(metadata: Mapping[str, Any]) -> str | None:
    runtime_id = metadata.get("runtimeId")
    return runtime_id if isinstance(runtime_id, str) and runtime_id else None
