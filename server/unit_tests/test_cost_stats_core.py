import json
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from agent_server.core.cost_stats import (
    estimate,
    price_table,
    start_date,
    tokens,
)


def test_rolling_30d_range_is_not_the_calendar_month():
    now = datetime(2026, 12, 5, 9, 55, tzinfo=UTC)
    assert start_date("7d", now) == "2026-11-29"
    assert start_date("30d", now) == "2026-11-06"
    assert start_date("month", now) == "2026-12-01"
    assert start_date("today", now) == "2026-12-05"
    with pytest.raises(ValueError):
        start_date("90d", now)


def test_usd_prices_convert_only_with_an_explicit_rate(monkeypatch):
    monkeypatch.setenv(
        "AGENT_SERVER_TOKEN_PRICE_TABLE",
        json.dumps(
            {
                "currency": "USD",
                "cnyPerUsd": "7.1",
                "cnyPerUsdSource": "ops rate 2026-12-05",
                "rates": {
                    "codex/*": {
                        "inputTokens": "1",
                        "outputTokens": "2",
                        "cachedInputTokens": "0.5",
                        "cacheWriteTokens": "0.5",
                    }
                },
            }
        ),
    )
    table = price_table()
    assert table.currency == "USD"
    assert table.output_currency == "CNY"
    assert table.factor == Decimal("7.1")
    assert table.exchange_rate_source == "ops rate 2026-12-05"
    usage = tokens(
        {"inputTokens": 1000, "outputTokens": 500, "cachedInputTokens": 100}
    )
    cost = estimate(usage, "codex", "any", table.rates)
    assert cost == Decimal("0.00195")
    assert cost * table.factor == Decimal("0.013845")


def test_without_an_explicit_rate_the_fixed_6_67_rate_is_used(monkeypatch):
    monkeypatch.setenv(
        "AGENT_SERVER_TOKEN_PRICE_TABLE",
        json.dumps({"currency": "USD", "rates": {}}),
    )
    table = price_table()
    assert table.output_currency == "CNY"
    assert table.factor == Decimal("6.67")
    assert table.exchange_rate_source == "固定汇率 6.67（运维配置）"


def test_cny_price_table_needs_no_conversion(monkeypatch):
    monkeypatch.setenv(
        "AGENT_SERVER_TOKEN_PRICE_TABLE",
        json.dumps({"currency": "CNY", "rates": {}}),
    )
    table = price_table()
    assert table.output_currency == "CNY"
    assert table.factor == Decimal(1)
    assert table.exchange_rate_source == "server token price table (CNY)"


@pytest.mark.parametrize("rate", ["0", "-1", "NaN", "Infinity", "abc"])
def test_invalid_cny_rates_are_rejected(monkeypatch, rate):
    monkeypatch.setenv(
        "AGENT_SERVER_TOKEN_PRICE_TABLE",
        json.dumps({"currency": "USD", "cnyPerUsd": rate, "rates": {}}),
    )
    with pytest.raises(ValueError):
        price_table()

def test_reference_rates_for_reported_models(monkeypatch):
    monkeypatch.delenv("AGENT_SERVER_TOKEN_PRICE_TABLE", raising=False)
    table = price_table()
    usage = tokens({"inputTokens": 1000000, "outputTokens": 0})
    for runtime, model, expected in [
        ("claude", "claude-opus-5-5", "4"),
        ("claude", "claude-haiku-5-5", "0.10"),
        ("dsh", "deepseek-flash", "0.30"),
    ]:
        assert estimate(usage, runtime, model, table.rates) == Decimal(expected)
    assert estimate(usage, "claude", "unknown", table.rates) is None


def test_codex_standard_long_and_cache_rates(monkeypatch):
    monkeypatch.delenv("AGENT_SERVER_TOKEN_PRICE_TABLE", raising=False)
    rates = price_table().rates
    for count, expected in [(272000, "0.54466"), (272001, "1.088824")]:
        usage = tokens(dict(inputTokens=count, outputTokens=100, cachedInputTokens=200, cacheWriteTokens=80))
        assert estimate(usage, "codex", "gpt-6.2-sol", rates) == Decimal(expected)
