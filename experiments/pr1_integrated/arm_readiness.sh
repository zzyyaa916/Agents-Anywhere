#!/bin/bash
# ARM readiness for the Windows joint window, run by the accepting account itself
# (e.g. ai-dsh) against ITS OWN environment built by build_accept_env.sh:
#   bash <env>/checkout/experiments/pr1_integrated/arm_readiness.sh <40-hex HEAD> [ENV_DIR]
# Uses only the caller's checkout, interpreters and passfile; nothing from another account.
# Prints one JSON object; exit 0 only when every check passes. Never prints secrets.
set -u
EXPECTED=${1:-}
ENV_DIR=${2:-$HOME/aa-pr1-accept}
PASSFILE=${AA_JOINT_PGPASSFILE:-$HOME/.pgpass}
declare -A R
ok() { R[$1]=$2; }
field() { sed -n "s/.*\"$1\": \"\\([^\"]*\\)\".*/\\1/p" "$ENV_DIR/env.json" | head -n 1; }

ok user "$(id -un)"; ok host "$(hostname)"
ROOT=$(field AA_JOINT_ORACLE_ROOT); SERVER_PY=$(field AA_JOINT_SERVER_PYTHON); CONNECTOR_PY=$(field AA_JOINT_CONNECTOR_PYTHON)
ok root "${ROOT:-missing}"
SELF_DIR=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
verify=$(bash "$SELF_DIR/build_accept_env.sh" verify "$ENV_DIR" 2>&1 | tail -n 1)
[ "$verify" = ok ] && ok ownEnvironment yes || ok ownEnvironment "no: $verify"
owned=yes
for path in "$ROOT" "$(readlink -f "$SERVER_PY" 2>/dev/null)" "$(readlink -f "$CONNECTOR_PY" 2>/dev/null)" "$PASSFILE"; do
  [ -n "$path" ] && [ "$(stat -c %U "$path" 2>/dev/null)" = "$(id -un)" ] || owned=no
done
ok noForeignPaths "$owned"
head=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo "git-refused")
ok head "$head"
[[ "$EXPECTED" =~ ^[0-9a-f]{40}$ && "$head" == "$EXPECTED" ]] && ok headMatches yes || ok headMatches no
command -v aa-task-run >/dev/null && ok aaTaskRun yes || ok aaTaskRun no
"$SERVER_PY" -c 'import redis,sys; sys.exit(0 if redis.Redis(host="127.0.0.1",port=56502,socket_timeout=5).ping() else 1)' 2>/dev/null \
  && ok redis yes || ok redis no
if [ -f "$PASSFILE" ] && [ "$(stat -c %a "$PASSFILE")" = 600 ] && grep -q ':aa_joint:' "$PASSFILE"; then ok pgPassfile yes; else ok pgPassfile no; fi
ok testServer "$(curl -fsS http://127.0.0.1:56541/api/v2/auth/config >/dev/null 2>&1 && echo yes || echo no)"
# Real admitted readiness exactly as the runner's remote oracle preflight runs it.
EVID="$HOME/.cache/aa-joint-readiness/$(date +%s%N)"; mkdir -p "$EVID"
pre=$(cd "$ROOT" && env AA_JOINT_TRANSPORT=local AA_JOINT_ORACLE_TARGET=arm AA_JOINT_ADMISSION=aa-task-run \
  AA_JOINT_ORACLE_ROOT="$ROOT" AA_JOINT_TEST_DATABASE=aa_joint_test_int AA_JOINT_PG_HOSTPORT=127.0.0.1:56501 \
  AA_JOINT_PG_USER=aa_joint AA_JOINT_PGPASSFILE="$PASSFILE" AA_JOINT_REDIS_PORT=56502 \
  AA_JOINT_SERVER_PYTHON="$SERVER_PY" AA_JOINT_CONNECTOR_PYTHON="$CONNECTOR_PY" \
  AA_JOINT_EVIDENCE_DIR="$EVID" python3 -I experiments/a8_joint_acceptance/claude_r1_oracle.py --preflight-only 2>/dev/null)
[ "$pre" = '{"preflight": true}' ] && ok oraclePreflight yes || ok oraclePreflight no
ok preflightEvidence "$EVID"
all=yes
for k in ownEnvironment noForeignPaths headMatches aaTaskRun redis pgPassfile testServer oraclePreflight; do
  [ "${R[$k]}" = yes ] || all=no
done
printf '{'; for k in "${!R[@]}"; do printf '"%s":"%s",' "$k" "${R[$k]}"; done; printf '"ready":"%s"}\n' "$all"
[ "$all" = yes ]
