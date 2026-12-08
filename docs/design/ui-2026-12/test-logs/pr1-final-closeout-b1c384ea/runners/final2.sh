#!/bin/bash
export PGPASSFILE=/var/lib/ai-agents/claude/.aa-int-secrets/pgpass-aa
# Final unified-candidate regression: one commit, every suite admitted via aa-task-run.
set -u
H=b8c6875441f307db4531e754ac85335bb563562b; W=/home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-integrated; B=/tmp/aa-claude-int/bin; O=/tmp/aa-claude-int/logs/final-$H; mkdir -p $O; cd $W
[ "$(git -c safe.directory='*' rev-parse HEAD)" = "$H" ] && [ -z "$(git -c safe.directory='*' status --porcelain)" ] || { echo "tree not clean at $H" > $O/ABORT; exit 3; }
echo "head=$H start=$(date -Is) node=$(/opt/node24/bin/node -v) TZ=Asia/Shanghai host=$(hostname)" > $O/meta
adm(){ n=$1; lim=$2; shift 2; rm -rf $HOME/pyt/*; timeout -k 30 $((lim+900)) ai-ssh arm "aa-task-run --class heavy -- timeout -k 30 $lim $*" > $O/$n.log 2>&1; echo "$n exit=$?" >> $O/meta; }
adm server-full 3600 $B/srv.sh
adm connector-full 3600 $B/con.sh
adm experiments 1800 $B/exp.sh
adm web-test 1800 $B/web.sh test
adm web-typecheck 1200 $B/web.sh typecheck
adm web-protocol 600 $B/web.sh protocol:check
adm dsk-test 1800 $B/dsk.sh test:main
adm dsk-typecheck 1200 $B/dsk.sh renderer:typecheck
adm dsh-check 2400 $B/dsh.sh check
mkdir -p $O/ta03 $O/dbround $O/ta07 $O/oracle $O/files
adm ta03 900 $B/pyharness.sh $W/experiments/pr1_integrated/ta03_dual_server.py $O/ta03
adm db-roundtrip 900 $B/pyharness.sh $W/experiments/pr1_integrated/db_roundtrip.py $O/dbround
adm ta07-10x 2000 $B/ta07.sh $O/ta07
export AA_JOINT_TRANSPORT=ai-ssh AA_JOINT_ORACLE_TARGET=arm AA_JOINT_ADMISSION=aa-task-run AA_JOINT_ORACLE_ROOT=$W AA_JOINT_TEST_DATABASE=aa_joint_test_int AA_JOINT_PG_HOSTPORT=127.0.0.1:56501 AA_JOINT_PG_USER=aa_joint AA_JOINT_PGPASSFILE=$HOME/.aa-int-secrets/pgpass-aa_joint-copy AA_JOINT_REDIS_PORT=56502
timeout 2400 python3 -I experiments/a8_joint_acceptance/claude_r1_oracle.py --receipt $O/oracle/receipt-oracle.json > $O/oracle-executor.log 2>&1; echo "oracle-executor exit=$?" >> $O/meta
timeout 2400 python3 -I experiments/a8_joint_acceptance/claude_a12_files.py --receipt $O/files/receipt-files.json > $O/files-executor.log 2>&1; echo "files-executor exit=$? (a12 FAIL by design off Windows)" >> $O/meta
echo "end=$(date -Is)" >> $O/meta
cd $O && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS
