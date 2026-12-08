#!/bin/bash
# One-command readiness of the ARM target for the Windows joint window, run by the
# operator's own SSH account on tokyo-arm-01 (the same account Windows will use):
#   ssh <target> 'bash <root>/experiments/pr1_integrated/arm_readiness.sh <expected-40-hex-HEAD>'
# Prints one JSON object; exit 0 only when every check passes. Never prints secrets.
set -u
EXPECTED=${1:-}
ROOT=$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)
TOOLS=/home/aa-fork/workspaces/AI项目/服务器探查/.ui-final-claude-tools
export PATH="$TOOLS/bin:$PATH"
PASSFILE=${AA_JOINT_PGPASSFILE:-$HOME/.pgpass}
declare -A R
ok() { R[$1]=$2; }

ok user "$(id -un)"; ok host "$(hostname)"
head=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo "git-refused")
ok head "$head"
[[ "$EXPECTED" =~ ^[0-9a-f]{40}$ && "$head" == "$EXPECTED" ]] && ok headMatches yes || ok headMatches no
[ -z "$(git -C "$ROOT" status --porcelain --untracked-files=normal 2>/dev/null || echo dirty)" ] && ok checkoutClean yes || ok checkoutClean no
[ -x "$ROOT/server/.venv/bin/python" ] && (cd "$ROOT/server" && .venv/bin/python -c 'import agent_server, connector' 2>/dev/null) && ok serverVenv yes || ok serverVenv no
command -v aa-task-run >/dev/null && ok aaTaskRun yes || ok aaTaskRun no
command -v redis-cli >/dev/null && [ "$(redis-cli -p 56502 PING 2>/dev/null)" = PONG ] && ok redis yes || ok redis no
if [ -f "$PASSFILE" ] && [ "$(stat -c %a "$PASSFILE")" = 600 ] && grep -q ':aa_joint:' "$PASSFILE"; then ok pgPassfile yes; else ok pgPassfile no; fi
ok testServer "$(curl -fsS http://127.0.0.1:56541/api/v2/auth/config >/dev/null 2>&1 && echo yes || echo no)"
# Real admitted readiness exactly as the runner's oracle preflight runs it (local transport on target).
pre=$(cd "$ROOT" && env AA_JOINT_TRANSPORT=local AA_JOINT_ORACLE_TARGET=arm AA_JOINT_ADMISSION=aa-task-run \
  AA_JOINT_ORACLE_ROOT="$ROOT" AA_JOINT_TEST_DATABASE=aa_joint_test_int AA_JOINT_PG_HOSTPORT=127.0.0.1:56501 \
  AA_JOINT_PG_USER=aa_joint AA_JOINT_PGPASSFILE="$PASSFILE" AA_JOINT_REDIS_PORT=56502 \
  AA_JOINT_EVIDENCE_DIR="$(mktemp -d)" python3 -I experiments/a8_joint_acceptance/claude_r1_oracle.py --preflight-only 2>/dev/null)
[ "$pre" = '{"preflight": true}' ] && ok oraclePreflight yes || ok oraclePreflight no
all=yes
for k in headMatches checkoutClean serverVenv aaTaskRun redis pgPassfile testServer oraclePreflight; do
  [ "${R[$k]}" = yes ] || all=no
done
printf '{'; for k in "${!R[@]}"; do printf '"%s":"%s",' "$k" "${R[$k]}"; done; printf '"ready":"%s"}\n' "$all"
[ "$all" = yes ]
