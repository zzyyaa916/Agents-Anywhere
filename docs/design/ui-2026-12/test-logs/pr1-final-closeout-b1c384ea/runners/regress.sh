#!/bin/bash
export PGPASSFILE=/var/lib/ai-agents/claude/.aa-int-secrets/pgpass-aa
# Sequential admitted regression on one commit; every suite: log, exit code, SHA256.
B=/tmp/aa-claude-int/bin; O=/tmp/aa-claude-int/logs/regress-${1:-b3cf43bd9e2ba77dc7a8c6e5ffb12d39dbbe1254}; mkdir -p $O
echo "head=b3cf43bd9e2ba77dc7a8c6e5ffb12d39dbbe1254 start=$(date -Is) node=$(/opt/node24/bin/node -v) TZ=Asia/Shanghai" > $O/meta
run(){ n=$1; shift; timeout -k 30 $(($1+600)) ai-ssh arm "aa-task-run --class heavy -- timeout -k 30 $1 ${*:2}" > $O/$n.log 2>&1; rc=$?; echo "$n exit=$rc" >> $O/meta; }
run server-full 3600 $B/srv.sh -p no:randomly
run connector-full 3600 $B/con.sh
run experiments 1200 $B/exp.sh
run web-test 1800 $B/web.sh test
run web-typecheck 1200 $B/web.sh typecheck
run web-protocol 600 $B/web.sh protocol:check
run dsk-test 1800 $B/dsk.sh test:main
run dsk-typecheck 1200 $B/dsk.sh renderer:typecheck
echo "end=$(date -Is)" >> $O/meta
(cd $O && sha256sum *.log meta > SHA256SUMS)
