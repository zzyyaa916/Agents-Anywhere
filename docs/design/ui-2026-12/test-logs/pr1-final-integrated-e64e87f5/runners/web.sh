#!/bin/bash
cd /home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated/web-next
export PATH=/opt/node24/bin:$PATH COREPACK_HOME=/tmp/aa-claude-final/corepack TZ=Asia/Shanghai
corepack yarn "$@"
