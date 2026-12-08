#!/bin/bash
export PGPASSFILE=/var/lib/ai-agents/claude/.aa-int-secrets/pgpass-aa
cd /home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated/desktop-workbench
export PATH=/opt/node24/bin:$PATH COREPACK_HOME=/tmp/aa-claude-final/corepack TZ=Asia/Shanghai ELECTRON_SKIP_BINARY_DOWNLOAD=1
corepack yarn "$@"
