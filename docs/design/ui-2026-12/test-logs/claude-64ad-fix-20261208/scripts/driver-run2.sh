#!/bin/bash
# usage: driver-run2.sh <label> <oracle|files> <admission> [unset-target]
R="/home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-claude"; cd "$R"
D="docs/design/ui-2026-12/test-logs/claude-64ad-fix-20261208/$1"; mkdir -p "$D"
case $2 in oracle) S=claude_r1_oracle.py; P=python3; RC=receipt-oracle.json;; files) S=claude_a12_files.py; P=connector/.venv/bin/python; RC=receipt-files.json;; esac
export AA_JOINT_TRANSPORT=ai-ssh AA_JOINT_ADMISSION=$3 AA_JOINT_ORACLE_TARGET=arm AA_JOINT_ORACLE_ROOT="$R" AA_JOINT_TEST_DATABASE=aa_joint_test_r1 AA_JOINT_PG_HOSTPORT=127.0.0.1:56501 AA_JOINT_PG_USER=aa_joint AA_JOINT_REDIS_PORT=56502
[ "$4" = "unset-target" ] && unset AA_JOINT_ORACLE_TARGET
CMD="$P experiments/a8_joint_acceptance/$S --profile /tmp/aa-$1-profile --receipt $D/$RC --run-id $1"
{ echo "cmd: $CMD"; env | grep ^AA_JOINT | sort; echo "head: $(git -c safe.directory=* rev-parse HEAD)"; echo "node: $(/opt/node24/bin/node -v) (host /opt/node24)"; echo "python: $($P -V)"; echo "tz: $(date +%Z%z)"; echo "start: $(date -u +%FT%TZ)"; } > "$D/run.meta"
timeout 1700 $CMD > "$D/driver.stdout.log" 2> "$D/driver.stderr.log"; echo "exit: $?" >> "$D/run.meta"; echo "end: $(date -u +%FT%TZ)" >> "$D/run.meta"
echo "$1 $(grep ^exit: $D/run.meta)"; for f in "$D"/*-*.stdout.log; do [ -f "$f" ] && echo "  $(basename $f): $(tail -1 $f)"; done; grep -hE "AA_JOINT_GOVERNANCE|admitted|exit=|error" "$D"/*.stderr.log | cut -c1-120; grep -E '"status"|"admission"|"targetSource"|"exitCode"' "$D/$RC" 2>/dev/null
