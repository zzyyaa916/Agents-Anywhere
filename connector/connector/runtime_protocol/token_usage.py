"""Only canonical final native counters; never estimate tokens from text."""

import asyncio
import hashlib
import json
from datetime import UTC, datetime

from connector.runtime_protocol import RuntimeTimelineItem
from connector.runtime_protocol.host import runtime_kv_store


async def publish(
    host,
    session_id,
    runtime,
    unit,
    usage,
    *,
    model="unknown",
    revision=1,
    client_message_id=None,
    occurred_at=None,
):
    if (
        not isinstance(usage, dict)
        or not unit
        or not {"inputTokens", "outputTokens"}.issubset(usage)
    ):
        return
    values = {
        name: usage.get(name, 0)
        for name in (
            "inputTokens",
            "outputTokens",
            "cachedInputTokens",
            "cacheWriteTokens",
        )
    }
    if (
        any(type(v) is not int or v < 0 for v in values.values())
        or values["cachedInputTokens"] + values["cacheWriteTokens"]
        > values["inputTokens"]
    ):
        return
    content = {
        "kind": "token_usage",
        "clientMessageId": client_message_id,
        "usage": values,
        "model": model or "unknown",
        "text": "Token 用量",
        **({"occurredAt": occurred_at} if occurred_at else {}),
    }
    digest = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
    await host.timeline_item_upsert(
        RuntimeTimelineItem(
            id="usage_"
            + hashlib.sha256((str(unit) + str(model)).encode()).hexdigest()[:32],
            session_id=session_id,
            type="system",
            role="system",
            status="done",
            order_seq=0,
            content_hash=digest,
            content=content,
            source={"runtime": runtime, "itemType": "token_usage"},
            revision=revision,
        )
    )


FIELDS = ("inputTokens", "outputTokens", "cachedInputTokens", "cacheWriteTokens")


def canonical(values):
    if (
        not isinstance(values, dict)
        or not {"inputTokens", "outputTokens"} <= values.keys()
    ):
        return None
    counts = {k: values.get(k, 0) for k in FIELDS}
    if any(type(v) is not int or v < 0 for v in counts.values()):
        return None
    if counts["cachedInputTokens"] + counts["cacheWriteTokens"] > counts["inputTokens"]:
        return None
    return counts


def codex_counts(value):
    if not isinstance(value, dict):
        return None
    return canonical(
        {**value, "cacheWriteTokens": value.get("cacheWriteInputTokens", 0)}
    )


async def publish_cumulative(
    host,
    session_id,
    runtime,
    scope,
    total,
    *,
    model,
    client_message_id=None,
    initial=None,
):
    """Persist adjacent deltas and an idempotent outbox before advancing delivery."""
    total = canonical(total)
    if total is None:
        return
    store = runtime_kv_store(host)
    key = (
        "cost-cumulative-v1/"
        + runtime
        + "/"
        + hashlib.sha256(scope.encode()).hexdigest()
    )
    state = dict(await asyncio.to_thread(store.get, key) or {})
    pending = state.get("pending")
    if pending:
        await publish(host, **pending)
        state.pop("pending")
        await asyncio.to_thread(store.set, key, state)
    previous = state.get("total") or initial or dict.fromkeys(FIELDS, 0)
    delta = {k: total[k] - previous[k] for k in FIELDS}
    # One late snapshot must not rewind the billing baseline.
    if any(value < 0 for value in delta.values()):
        candidate = state.get("reset_candidate")
        if candidate is None:
            state["reset_candidate"] = total
            await asyncio.to_thread(store.set, key, state)
            return
        delta = {k: total[k] - candidate[k] for k in FIELDS}
        if canonical(delta) is None or not any(delta.values()):
            return
        state.pop("reset_candidate")
        state["generation"] = state.get("generation", 0) + 1
    elif state.pop("reset_candidate", None) is not None:
        await asyncio.to_thread(store.set, key, state)
    if canonical(delta) is None or not any(delta.values()):
        return
    endpoint = hashlib.sha256(json.dumps(total, sort_keys=True).encode()).hexdigest()
    generation = state.get("generation", 0)
    unit = scope + "/" + endpoint
    if generation:
        unit += "/reset-" + str(generation)
    pending = {
        "session_id": session_id,
        "runtime": runtime,
        "unit": unit,
        "usage": delta,
        "model": model,
        "client_message_id": client_message_id,
        "occurred_at": datetime.now(UTC).isoformat(),
    }
    state.update(total=total, pending=pending)
    await asyncio.to_thread(store.set, key, state)
    await publish(host, **pending)
    state.pop("pending")
    await asyncio.to_thread(store.set, key, state)


async def publish_claude(host, session_id, unit, message, client_message_id=None):
    def field(key):
        return (
            message.get(key)
            if isinstance(message, dict)
            else getattr(message, key, None)
        )

    models = field("model_usage") or field("modelUsage")
    row = field("usage")
    if not models and (
        not isinstance(row, dict)
        or not {"input_tokens", "output_tokens"} <= row.keys()
        or not any(
            row.get(k, 0)
            for k in (
                "input_tokens",
                "output_tokens",
                "cache_read_input_tokens",
                "cache_creation_input_tokens",
            )
        )
    ):
        return
    native_id = str(field("session_id") or field("sessionId") or session_id)
    store = runtime_kv_store(host)
    mode_key = "cost-claude-source/" + hashlib.sha256(native_id.encode()).hexdigest()
    mode = (await asyncio.to_thread(store.get, mode_key) or {}).get("mode")
    if isinstance(models, dict) and models and mode != "per_turn":
        if mode is None:
            await asyncio.to_thread(store.set, mode_key, {"mode": "cumulative"})
        for model, row in models.items():
            if not isinstance(row, dict) or not {
                "inputTokens",
                "outputTokens",
            }.issubset(row):
                continue
            raw = [
                row.get(k, 0)
                for k in (
                    "inputTokens",
                    "outputTokens",
                    "cacheReadInputTokens",
                    "cacheCreationInputTokens",
                )
            ]
            if any(type(v) is not int or v < 0 for v in raw):
                continue
            await publish_cumulative(
                host,
                session_id,
                "claude",
                native_id + "/" + model,
                {
                    "inputTokens": raw[0] + raw[2] + raw[3],
                    "outputTokens": raw[1],
                    "cachedInputTokens": raw[2],
                    "cacheWriteTokens": raw[3],
                },
                model=model,
                client_message_id=client_message_id,
            )
        return
    # Never mix a partial result.usage with later cumulative model snapshots.
    if mode == "cumulative":
        return
    if isinstance(row, dict) and {"input_tokens", "output_tokens"}.issubset(row):
        raw = [
            row.get(k, 0)
            for k in (
                "input_tokens",
                "output_tokens",
                "cache_read_input_tokens",
                "cache_creation_input_tokens",
            )
        ]
        if all(type(v) is int and v >= 0 for v in raw):
            if not any(raw):
                return
            if mode is None:
                await asyncio.to_thread(store.set, mode_key, {"mode": "per_turn"})
            await publish(
                host,
                session_id,
                "claude",
                unit,
                {
                    "inputTokens": raw[0] + raw[2] + raw[3],
                    "outputTokens": raw[1],
                    "cachedInputTokens": raw[2],
                    "cacheWriteTokens": raw[3],
                },
                client_message_id=client_message_id,
            )
