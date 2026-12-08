#!/bin/bash
export PGPASSFILE=/var/lib/ai-agents/claude/.aa-int-secrets/pgpass-aa
# 10 sequential runs of the TA-07 timing test inside ONE admitted task; per-run exit codes.
for i in $(seq 1 10); do
  /tmp/aa-claude-int/bin/srv.sh "tests/test_backend_mvp.py::test_session_metadata_update_does_not_clear_unread_turn_end" --durations=1 > "$1/run$i.log" 2>&1
  echo "run$i exit=$?" >> "$1/summary"
  grep -h 'call ' "$1/run$i.log" | head -n 1 >> "$1/summary"
done
