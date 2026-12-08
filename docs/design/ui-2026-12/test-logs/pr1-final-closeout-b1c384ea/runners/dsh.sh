#!/bin/bash
export PGPASSFILE=/var/lib/ai-agents/claude/.aa-int-secrets/pgpass-aa
export TMPDIR=$HOME/pyt
cd /home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated/dsh-bridge-next
export PATH=/opt/node24/bin:$HOME/.local/bin:/home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated/connector/.venv/bin:$PATH COREPACK_HOME=/tmp/aa-claude-final/corepack TZ=Asia/Shanghai
export AGENT_SERVER_TEST_DB_URL=postgresql+asyncpg://aa@127.0.0.1:56501/aa_int_test
corepack yarn "$@"
