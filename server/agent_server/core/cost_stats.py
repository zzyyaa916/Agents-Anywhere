from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation

FIELDS = ("inputTokens", "outputTokens", "cachedInputTokens", "cacheWriteTokens")


def tokens(value):
    if not isinstance(value, dict) or not {"inputTokens", "outputTokens"}.issubset(
        value
    ):
        raise ValueError("invalid usage")
    result = {key: value.get(key, 0) for key in FIELDS}
    if any(type(v) is not int or not 0 <= v <= 10**15 for v in result.values()):
        raise ValueError("invalid tokens")
    if result["cachedInputTokens"] + result["cacheWriteTokens"] > result["inputTokens"]:
        raise ValueError("cached input exceeds input")
    return result


def price_table():
    try:
        table = json.loads(os.environ.get("AGENT_SERVER_TOKEN_PRICE_TABLE", "{}"))
        currency = table.get("currency", "USD")
        if currency not in {"USD", "CNY"}:
            raise ValueError("currency")
        rates = {}
        for key, row in table.get("rates", {}).items():
            values = {name: Decimal(str(row[name])) for name in FIELDS}
            if any(not v.is_finite() or v < 0 for v in values.values()):
                raise ValueError("price")
            rates[key] = values
        return currency, rates
    except (ValueError, TypeError, KeyError, InvalidOperation, AttributeError) as exc:
        raise ValueError("invalid server token price table") from exc


def estimate(usage, runtime, model, rates):
    rate = rates.get(runtime + "/" + model) or rates.get(runtime + "/*")
    if rate is None:
        return None
    return sum(
        Decimal(
            usage[k] - usage["cachedInputTokens"] - usage["cacheWriteTokens"]
            if k == "inputTokens"
            else usage[k]
        )
        * rate[k]
        for k in FIELDS
    ) / Decimal(1000000)


def start_date(period, now=None):
    now = now or datetime.now(UTC)
    if period == "today":
        return now.date().isoformat()
    if period == "7d":
        return (now.date() - timedelta(days=6)).isoformat()
    if period == "month":
        return now.replace(day=1).date().isoformat()
    raise ValueError("invalid range")
