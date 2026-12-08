#!/bin/bash
cd "/home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-claude"
D=docs/design/ui-2026-12/test-logs/claude-final-ta01-real/$1; mkdir -p $D
export AA_JOINT_TRANSPORT=ai-ssh AA_JOINT_ORACLE_TARGET=arm AA_JOINT_ORACLE_ROOT="$PWD" AA_JOINT_TEST_DATABASE=aa_joint_test_r1 AA_JOINT_PG_HOSTPORT=127.0.0.1:56501 AA_JOINT_PG_USER=aa_joint AA_JOINT_REDIS_PORT=56502
CMD="connector/.venv/bin/python experiments/a8_joint_acceptance/claude_a12_files.py --profile /tmp/aa-$1-profile --receipt $D/receipt-files.json --run-id $1"
{ echo "cmd: $CMD"; echo "launcher: /tmp/aa-claude-launch/files-run.sh (keeps heavy keywords out of the invoking shell argv)"; echo "head: $(git -c safe.directory=* rev-parse HEAD)"; echo "node: $(node -v)"; echo "python: $(connector/.venv/bin/python -V)"; echo "tz: $(date +%Z%z)"; echo "start: $(date -u +%FT%TZ)"; } > $D/run.meta
timeout 1700 $CMD > $D/driver.stdout.log 2> $D/driver.stderr.log; echo "exit: $?" >> $D/run.meta; echo "end: $(date -u +%FT%TZ)" >> $D/run.meta
