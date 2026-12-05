import asyncio
from datetime import UTC, datetime

import pytest

from connector import logging
from connector.core.runtime_logs import RuntimeLogStore
from connector.local import system_logs
from connector.logging import RpcLogSink, logger


@pytest.fixture
def journal(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_CONNECTOR_KV_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(system_logs.runtime_owner, "system_home", lambda: tmp_path)
    monkeypatch.setattr(logging, "_LOG_LEVEL", "INFO")
    store = RuntimeLogStore(tmp_path / ".agents-anywhere" / "logs")
    now = datetime.now(UTC).isoformat()
    store.append(
        [
            {
                "source": "connector",
                "record": {
                    "time": now,
                    "level": "info",
                    "name": "test",
                    "message": "Authorization: Bearer fixture-private-value",
                },
            },
            {
                "source": "bridge",
                "record": {
                    "time": now,
                    "level": "debug",
                    "name": "bridge",
                    "message": "debug record",
                },
            },
            {
                "source": "bridge",
                "record": {
                    "time": now,
                    "level": "warning",
                    "name": "bridge",
                    "message": "warning record",
                },
            },
        ]
    )
    store.close()
    return tmp_path


def test_logs_reuse_journal_redact_and_filter_lowercase_bridge_levels(journal):
    result = system_logs.read({})
    assert len(result["items"]) == 2
    assert "fixture-private-value" not in str(result)
    assert "[REDACTED]" in str(result)
    assert len(system_logs.read({"level": "DEBUG"})["items"]) == 3
    assert len(system_logs.read({"level": "WARNING"})["items"]) == 1
    logging._LOG_LEVEL = "INFO"
    logging.load_logging_level()
    assert logging.get_logging_level() == "WARNING"


@pytest.mark.parametrize(
    "params",
    [{"limit": 1001}, {"limit": 0, "level": "DEBUG"}, {"limit": True}, {"level": "TRACE"}, {"path": "/etc/passwd"}],
)
def test_log_rpc_rejects_unbounded_queries_and_paths(journal, params):
    with pytest.raises(ValueError):
        system_logs.read(params)
    assert logging.get_logging_level() == "INFO"


def test_saved_level_changes_existing_sink_without_a_restart(journal):
    seen = []
    sink = RpcLogSink(lambda method, payload: seen.append(payload)).install()
    try:
        logger.debug("not included")
        assert not seen
        logging.set_logging_level("DEBUG")
        logger.debug("now included")
        assert seen[-1]["message"] == "now included"
        logging.set_logging_level("WARNING")
        count = len(seen)
        logger.info("not included either")
        assert len(seen) == count
        logger.warning("warning included")
        assert seen[-1]["message"] == "warning included"
    finally:
        asyncio.run(sink.close())
