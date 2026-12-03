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


def codex_mcp_arguments(rows):
    import json

    result = []
    for row in rows:
        prefix = "mcp_servers." + json.dumps(row["id"]) + "."
        values = (
            {"command": row["command"][0], "args": row["command"][1:]}
            if row.get("command")
            else {"url": row["url"]}
        )
        for key, value in values.items():
            result.extend(["-c", prefix + key + "=" + json.dumps(value)])
        for group, native in (("env", "env"), ("headers", "http_headers")):
            for key, value in row.get(group, {}).items():
                result.extend(
                    [
                        "-c",
                        prefix
                        + native
                        + "."
                        + json.dumps(key)
                        + "="
                        + json.dumps(value),
                    ]
                )
    return result
