#!/bin/bash
cd /home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-claude/server
export AGENT_SERVER_TEST_DB_URL=postgresql+asyncpg://aa@127.0.0.1:56501/aa_r1_test TZ=Asia/Shanghai
exec .venv/bin/python -m pytest -q -p no:cacheprovider "$@"
