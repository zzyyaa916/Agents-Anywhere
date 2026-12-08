#!/bin/bash
export PGPASSFILE=/var/lib/ai-agents/claude/.aa-int-secrets/pgpass-aa
# pyharness.sh SCRIPT OUTDIR : run an integration harness from server/ with the server venv
export TMPDIR=$HOME/pyt TZ=Asia/Shanghai TA03_PG=postgresql://aa@127.0.0.1:56501 TA03_REDIS=redis://127.0.0.1:56502/7
cd /home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated/server; export PYTHONPATH=/home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated/server
exec /home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated/server/.venv/bin/python "$@"
