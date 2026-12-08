#!/bin/bash
cd /home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-claude/connector
export TZ=Asia/Shanghai
exec .venv/bin/python -m pytest -q -p no:cacheprovider "$@"
