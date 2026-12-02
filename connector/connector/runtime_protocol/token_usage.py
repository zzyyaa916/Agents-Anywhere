"""Only canonical final native counters; never estimate tokens from text."""

import hashlib
import json

from connector.runtime_protocol import RuntimeTimelineItem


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


async def publish_claude(host, session_id, unit, message, client_message_id=None):
    def field(key):
        return (
            message.get(key)
            if isinstance(message, dict)
            else getattr(message, key, None)
        )

    models = field("model_usage") or field("modelUsage")
    if isinstance(models, dict) and models:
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
                model=model,
                client_message_id=client_message_id,
            )
        return
    row = field("usage")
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
