"""Startup MCP projection. Callers must never log the returned secret-bearing map."""


def validate_mcp_entries(value):
    if not isinstance(value, list) or len(value) > 100:
        raise ValueError("Invalid MCP configuration")
    result = []
    for row in value:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise ValueError("Invalid MCP configuration")  # noqa: TRY004 -- configuration validation boundary
        command = row.get("command")
        url = row.get("url")
        if bool(command) == bool(url) or (
            command
            and (
                not isinstance(command, list)
                or any(not isinstance(a, str) or "\x00" in a for a in command)
            )
        ):
            raise ValueError("Invalid MCP configuration")
        if url and (not isinstance(url, str) or not url.startswith("https://")):
            raise ValueError("Invalid MCP configuration")
        if not isinstance(row.get("env", {}), dict) or not isinstance(
            row.get("headers", {}), dict
        ):
            raise ValueError("Invalid MCP configuration")  # noqa: TRY004 -- configuration validation boundary
        result.append(row)
    return result


def sdk_mcp_servers(rows):
    result = {}
    for row in rows:
        if row.get("command"):
            result[row["id"]] = {
                "command": row["command"][0],
                "args": row["command"][1:],
                "env": row.get("env", {}),
            }
        else:
            result[row["id"]] = {
                "type": "http",
                "url": row["url"],
                "headers": row.get("headers", {}),
            }
    return result


def codex_mcp_arguments(rows, environment):
    import hashlib
    import json
    import sys
    from pathlib import Path

    result = []
    for row in rows:
        prefix = "mcp_servers." + json.dumps(row["id"]) + "."
        scope = (
            "AA_MANAGED_MCP_"
            + hashlib.sha256(row["id"].encode()).hexdigest()[:24].upper()
        )
        if row.get("command"):
            variable = scope + "_STDIO"
            environment[variable] = json.dumps(
                {"command": row["command"], "env": row.get("env", {})}
            )
            values = {
                "command": sys.executable,
                "args": [str(Path(__file__).with_name("mcp_stdio.py")), variable],
                "env_vars": [variable],
            }
        else:
            values = {"url": row["url"]}
        for key, value in values.items():
            result.extend(["-c", prefix + key + "=" + json.dumps(value)])
        if not row.get("command"):
            for key, value in row.get("headers", {}).items():
                variable = (
                    scope
                    + "_HEADER_"
                    + hashlib.sha256(key.encode()).hexdigest()[:24].upper()
                )
                environment[variable] = value
                result.extend(
                    [
                        "-c",
                        prefix
                        + "env_http_headers."
                        + json.dumps(key)
                        + "="
                        + json.dumps(variable),
                    ]
                )
    return result
