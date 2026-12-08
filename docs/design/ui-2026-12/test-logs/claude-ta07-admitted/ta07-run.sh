#!/bin/bash
R="/home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-claude"
E="$R/docs/design/ui-2026-12/test-logs/claude-ta07-admitted"; OUT="$E/$1"
mkdir -p "$OUT"
REMOTE="set -eu; cd $(printf %q "$R/server"); timeout -k 15 1500 aa-task-run --class heavy -- timeout -k 15 1200 /usr/bin/env AGENT_SERVER_TEST_DB_URL=postgresql+asyncpg://aa_joint@127.0.0.1:56501/aa_joint_test_r1 TA07_REDIS_URL=redis://127.0.0.1:56502/0 TZ=Asia/Shanghai sh -c 'AGENT_SERVER_SECRET=\"\$(openssl rand -hex 32)\"; export AGENT_SERVER_SECRET; exec \"\$@\"' ta07 .venv/bin/python $(printf %q "$E/ta07_harness.py") $(printf %q "$OUT") 10 $(printf %q "$E")"
{ echo "remote(stdin): $REMOTE"; echo "transport: ai-ssh arm bash -s"; echo "head: $(git -C "$R" -c safe.directory=* rev-parse HEAD)"; echo "node: $(node -v)"; echo "python: $($R/server/.venv/bin/python -V)"; echo "tz: $(date +%Z%z)"; echo "start: $(date -u +%FT%TZ)"; } > "$OUT/run.meta"
printf '%s\n' "$REMOTE" | timeout 1600 ai-ssh arm 'bash -s' > "$OUT/harness.stdout.log" 2> "$OUT/harness.stderr.log"
echo "exit: $?" >> "$OUT/run.meta"; echo "end: $(date -u +%FT%TZ)" >> "$OUT/run.meta"
