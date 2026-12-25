from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation

# Fixed operations rate: the only place to change the CNY conversion.
DEFAULT_CNY_PER_USD = Decimal("6.67")
DEFAULT_CNY_PER_USD_SOURCE = "固定汇率 6.67（运维配置）"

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


@dataclass(frozen=True)
class PriceTable:
    """Parsed server price table plus its explicit CNY conversion source.

    Cost figures are only labelled CNY when the table is already in CNY or the
    operator configured an explicit CNY-per-USD rate. Without that rate we keep
    the table currency and never invent a conversion.
    """

    currency: str
    rates: dict
    cny_per_usd: Decimal | None
    rate_source: str | None

    @property
    def output_currency(self) -> str:
        if self.currency == "CNY":
            return "CNY"
        return "CNY" if self.cny_per_usd is not None else self.currency

    @property
    def factor(self) -> Decimal | None:
        if self.currency == "CNY":
            return Decimal(1)
        return self.cny_per_usd

    @property
    def exchange_rate_source(self) -> str | None:
        if self.currency == "CNY":
            return "server token price table (CNY)"
        return self.rate_source if self.cny_per_usd is not None else None


def price_table() -> PriceTable:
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
        # Reference USD per million, standard 5-minute cache writes and
        # DeepSeek peak rates. An explicit rates map replaces these defaults.
        # https://platform.claude.com/docs/en/about-claude/pricing
        # https://api-docs.deepseek.com/quick_start/pricing/
        if currency == "USD" and "rates" not in table:
            # OpenAI Standard USD / MTok, 5-minute cache writes.
            # https://developers.openai.com/api/docs/pricing/
            defaults = {
                "codex/gpt-6.3-astra": ("8", "40", ".40", "10"),
                "codex/gpt-6.1-sol": ("2", "10", ".10", "2.50"),
                "codex/gpt-6.2-sol": ("2", "10", ".10", "2.50"),
                "codex/gpt-6.1-terra": ("1", "5", ".05", "1.25"),
                "codex/gpt-6-luna": (".10", ".50", ".01", ".125"),
                "claude/claude-opus-5-5": ("4", "20", "0.20", "5"),
                "claude/claude-haiku-5-5": ("0.10", "0.50", "0.01", "0.125"),
                "dsh/deepseek-flash": ("0.30", "1.20", "0.006", "0.30"),
            }
            rates = {
                key: dict(zip(FIELDS, map(Decimal, values), strict=True))
                for key, values in defaults.items()
            }
            for key, row in list(rates.items()):
                if key.startswith("codex/"):
                    rates[key + ":long"] = {
                        field: value * (Decimal("1.5") if field == "outputTokens" else 2)
                        for field, value in row.items()
                    }
        raw_rate = table.get("cnyPerUsd")
        cny_per_usd = None
        if raw_rate is not None:
            cny_per_usd = Decimal(str(raw_rate))
            if not cny_per_usd.is_finite() or cny_per_usd <= 0:
                raise ValueError("cnyPerUsd")
        elif currency == "USD":
            cny_per_usd = DEFAULT_CNY_PER_USD
        source = table.get("cnyPerUsdSource")
        if source is not None and (
            not isinstance(source, str) or not source.strip() or len(source) > 200
        ):
            raise ValueError("cnyPerUsdSource")
        if cny_per_usd is not None and not source:
            source = (
                "AGENT_SERVER_TOKEN_PRICE_TABLE cnyPerUsd"
                if raw_rate is not None
                else DEFAULT_CNY_PER_USD_SOURCE
            )
        return PriceTable(
            currency=currency,
            rates=rates,
            cny_per_usd=cny_per_usd,
            rate_source=source.strip() if isinstance(source, str) else None,
        )
    except (ValueError, TypeError, KeyError, InvalidOperation, AttributeError) as exc:
        raise ValueError("invalid server token price table") from exc


def estimate(usage, runtime, model, rates):
    key = runtime + "/" + model
    rate = rates.get(key) or rates.get(runtime + "/*")
    if runtime == "codex" and usage["inputTokens"] > 272000:
        rate = rates.get(key + ":long", rate)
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
    if period == "30d":
        return (now.date() - timedelta(days=29)).isoformat()
    if period == "month":
        return now.replace(day=1).date().isoformat()
    raise ValueError("invalid range")
