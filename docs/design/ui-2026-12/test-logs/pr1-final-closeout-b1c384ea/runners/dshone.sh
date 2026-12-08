#!/bin/bash
export PGPASSFILE=/var/lib/ai-agents/claude/.aa-int-secrets/pgpass-aa
# dshone.sh TREE testfile : run one dsh-bridge-next test file in TREE (node_modules from the integrated tree)
T=$1; shift; cd $T/dsh-bridge-next
export TMPDIR=$HOME/pyt PATH=/opt/node24/bin:$HOME/.local/bin:$PATH TZ=Asia/Shanghai AA_TEST_PYTHON=/home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated/connector/.venv/bin/python
[ -e node_modules ] || ln -s /home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated/dsh-bridge-next/node_modules node_modules
exec node_modules/.bin/tsx --test "$@"
