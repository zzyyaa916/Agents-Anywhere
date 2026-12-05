"""Read the existing Connector journal; never accept client-supplied paths."""

import json

from connector.core import runtime_owner
from connector.core.runtime_logs import RuntimeLogStore
from connector.logging import get_logging_level, set_logging_level
from connector.mesh.log_redaction import redact


def read(params):
    if set(params) - {"limit", "level"}:
        raise ValueError("invalid_log_parameters")
    limit = params.get("limit", 200)
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 1000:
        raise ValueError("invalid_log_limit")
    if "level" in params:
        level = params["level"]
        if level not in {"DEBUG", "INFO", "WARNING"}:
            raise ValueError("invalid_log_level")
        set_logging_level(level)
    store = RuntimeLogStore(runtime_owner.system_home() / ".agents-anywhere" / "logs")
    try:
        rows = store.rows()[-limit:]
        result, size = [], 64
        minimum = {"DEBUG": 10, "INFO": 20, "WARNING": 30}[get_logging_level()]
        for row in reversed(rows):
            record = row["record"]
            if {
                "TRACE": 5,
                "DEBUG": 10,
                "INFO": 20,
                "SUCCESS": 25,
                "WARNING": 30,
                "ERROR": 40,
                "CRITICAL": 50,
            }.get(str(record.get("level", "INFO")).upper(), 20) < minimum:
                continue
            clean = {
                key: redact(value) if isinstance(value, str) else value
                for key, value in record.items()
            }
            encoded = json.dumps(clean, ensure_ascii=False)
            size += len(encoded.encode()) + 2
            if size > 512 * 1024:
                break
            result.append(clean)
        return {"items": list(reversed(result)), "level": get_logging_level()}
    finally:
        store.close()
