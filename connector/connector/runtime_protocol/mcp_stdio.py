"""Restore one managed MCP environment without secrets in launch arguments."""

import json
import os
import sys


def main():
    try:
        config = json.loads(os.environ.pop(sys.argv[1]))
        command, overrides = config["command"], config.get("env", {})
        if (
            not isinstance(command, list)
            or not command
            or not all(isinstance(v, str) and v and "\0" not in v for v in command)
            or not isinstance(overrides, dict)
            or not all(
                isinstance(k, str) and isinstance(v, str) for k, v in overrides.items()
            )
        ):
            raise ValueError("Invalid MCP configuration")
        environment = {
            k: v for k, v in os.environ.items() if not k.startswith("AA_MANAGED_MCP_")
        }
        environment.update(overrides)
        os.execvpe(command[0], command, environment)
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        sys.stderr.write("Managed MCP configuration is invalid or unavailable\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
