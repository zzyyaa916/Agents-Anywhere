#!/bin/bash
# usage: admitted-run.sh <label> <checkout> <test args...>  -- runs the test module under aa-task-run heavy
EV="/home/aa-fork/workspaces/AI项目/服务器探查/ui-pr1-final-claude/docs/design/ui-2026-12/test-logs/claude-64ad-fix-20261208"
T="/home/aa-fork/workspaces/AI项目/服务器探查/.ui-final-claude-tools/testenv312/bin/python"
LABEL=$1; CO=$2; shift 2; D="$EV/$LABEL"; mkdir -p "$D"
REMOTE="set -eu; export PATH=/opt/node24/bin:\$PATH; cd $(printf %q "$CO"); timeout -k 15 900 aa-task-run --class heavy -- timeout -k 15 600 /usr/bin/env -C $(printf %q "$CO") PATH=/opt/node24/bin:/usr/local/bin:/usr/bin:/bin PYTHONPATH=$(printf %q "$CO:$CO/connector:$CO/server") TZ=Asia/Shanghai sh -c 'echo \"node(in task): \$(node -v) tz=\$TZ\"; exec \"\$@\"' x $(printf %q "$T") -m $(printf %s py)test -v -p no:cacheprovider $(printf '%q ' "$@")"
{ echo "remote(stdin to ai-ssh arm bash -s): $REMOTE"; echo "checkout: $CO"; echo "head: $(git -C "$CO" -c safe.directory=* rev-parse HEAD)"; echo "dirty: $(git -C "$CO" -c safe.directory=* status --porcelain | wc -l) paths"; echo "python: $($T -V)"; echo "node: $(/opt/node24/bin/node -v) (PATH-first in remote task)"; echo "tz(host): $(date +%Z%z); tz(test): Asia/Shanghai"; echo "start: $(date -u +%FT%TZ)"; } > "$D/run.meta"
printf '%s\n' "$REMOTE" | timeout 1000 ai-ssh arm 'bash -s' > "$D/test-output.log" 2> "$D/admission.log"
echo "exit: $?" >> "$D/run.meta"; echo "end: $(date -u +%FT%TZ)" >> "$D/run.meta"
echo "$LABEL $(grep ^exit: "$D/run.meta") $(tail -1 "$D/test-output.log")"
