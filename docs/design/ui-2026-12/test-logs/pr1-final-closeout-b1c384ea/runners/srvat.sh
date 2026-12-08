#!/bin/bash
export PGPASSFILE=/var/lib/ai-agents/claude/.aa-int-secrets/pgpass-aa
export TMPDIR=/var/lib/ai-agents/claude/pyt
# srvat.sh WORKTREE pytest-args...  (server tests of another tree, both packages from that tree)
T=$1; shift; cd $T/server
export AGENT_SERVER_SECRET=$(openssl rand -hex 32)
export AGENT_SERVER_TEST_DB_URL=postgresql+asyncpg://aa@127.0.0.1:56501/${AA_DB:-aa_int_test} TZ=Asia/Shanghai PYTHONPATH=$T/server:$T/connector
exec /home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated/server/.venv/bin/python -m pytest -q -p no:cacheprovider --basetemp=/var/lib/ai-agents/claude/pyt/$(basename $0 .sh)-$$ "$@"
