#!/bin/bash
export PGPASSFILE=/var/lib/ai-agents/claude/.aa-int-secrets/pgpass-aa
export TMPDIR=/var/lib/ai-agents/claude/pyt
cd /home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated/connector
export TZ=Asia/Shanghai PYTHONPATH=/home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated/connector
exec /home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated/connector/.venv/bin/python -m pytest -q -p no:cacheprovider --basetemp=/var/lib/ai-agents/claude/pyt/$(basename $0 .sh)-$$ "$@"
