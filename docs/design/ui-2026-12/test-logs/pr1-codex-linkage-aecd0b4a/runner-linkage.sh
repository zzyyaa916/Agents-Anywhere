#!/bin/bash
set -u
H=aecd0b4a387000b977046e77d3424699d474ef89; W=/home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated; B=/tmp/aa-claude-int/bin; O=/tmp/aa-claude-int/logs/linkage-$H; mkdir -p $O
echo "head=$H start=$(date -Is) node=$(/opt/node24/bin/node -v) TZ=Asia/Shanghai" > $O/meta
adm(){ n=$1; lim=$2; shift 2; rm -rf $HOME/pyt/t-*; timeout -k 30 $((lim+3600)) ai-ssh arm "aa-task-run --class heavy -- timeout -k 30 $lim $*" > $O/$n.log 2>&1; echo "$n exit=$?" >> $O/meta; }
adm connector-full 1800 $B/con.sh
adm server-connector-pipeline 900 $B/srv.sh tests/test_connector_pipeline.py tests/test_auto_consume_restriction.py
adm dsk-test 1800 $B/dsk.sh test:main
adm dsk-typecheck 1200 $B/dsk.sh renderer:typecheck
adm dsh-check 2400 $B/dsh.sh check
echo "end=$(date -Is)" >> $O/meta
cd $O && sha256sum * > SHA256SUMS
