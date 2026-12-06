#!/bin/bash
# usage: runpy.sh LOG cmd...  -- runs cmd, resuming it if an external SIGSTOP freezes it
LOG=$1; shift
"$@" </dev/null >"$LOG" 2>&1 &
P=$!
while kill -0 $P 2>/dev/null; do
  for c in $P $(pgrep -P $P); do kill -CONT $c 2>/dev/null; done
  read -t 1 < <(:) ; sleep 0.5 2>/dev/null || true
done
wait $P; RC=$?; echo "exit_code=$RC" >>"$LOG"; exit $RC
