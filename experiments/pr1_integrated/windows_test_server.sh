#!/bin/bash
# Isolated Windows-acceptance Server on the ARM host: dedicated PG DB, dedicated
# Redis DB/prefix, random secret kept in a 0600 file, loopback only.
# usage: windows_test_server.sh start|stop|status
set -euo pipefail
SELF=$(readlink -f "$0")
W=$(cd "$(dirname "$0")/../.." && pwd)
D=${AA_WIN_DIR:-/tmp/aa-claude-int/winsrv}; PORT=${AA_WIN_PORT:-56541}
PG=${AA_WIN_PG:-postgresql://aa@127.0.0.1:56501}; DB=aa_win_accept_test
export AGENT_SERVER_DB_URL="${PG/postgresql:/postgresql+asyncpg:}/$DB"
export AGENT_SERVER_REDIS_URL=${AA_WIN_REDIS:-redis://127.0.0.1:56502/8} AGENT_SERVER_REDIS_PREFIX=aa-win-accept
export AGENT_SERVER_FILES_LOCAL_ROOT=$D/files TZ=Asia/Shanghai
PY=$W/server/.venv/bin/python
case ${1:-status} in
start)
  mkdir -p "$D/files"; chmod 700 "$D"
  [ -s "$D/secret" ] || (umask 077; openssl rand -hex 32 > "$D/secret")
  export AGENT_SERVER_SECRET=$(cat "$D/secret")
  $PY -c "import asyncio,asyncpg
async def m():
  c=await asyncpg.connect('$PG/postgres')
  if not await c.fetchval('select 1 from pg_database where datname=\$1','$DB'): await c.execute('CREATE DATABASE \"$DB\"')
  await c.close()
asyncio.run(m())"
  (cd "$W/server" && $PY -m agent_server.infra.db.migrations upgrade)
  cd "$W/server"; nohup $PY -m uvicorn agent_server.app:create_app --factory --host 127.0.0.1 --port $PORT \
    --no-access-log > "$D/server.log" 2>&1 & echo $! > "$D/pid"
  for _ in $(seq 60); do curl -fsS "http://127.0.0.1:$PORT/api/v2/auth/config" >/dev/null 2>&1 && break; sleep 1; done
  "$SELF" status ;;
stop) [ -f "$D/pid" ] && kill "$(cat "$D/pid")" 2>/dev/null; rm -f "$D/pid"; echo stopped ;;
status)
  pid=$(cat "$D/pid" 2>/dev/null || true)
  up=$(curl -fsS "http://127.0.0.1:$PORT/api/v2/auth/config" >/dev/null 2>&1 && echo yes || echo no)
  head=$(git -c safe.directory='*' -C "$W" rev-parse HEAD)
  printf '{"server":"http://127.0.0.1:%s","pid":"%s","healthy":"%s","head":"%s","db":"%s","redis":"%s","prefix":"aa-win-accept"}\n' \
    "$PORT" "$pid" "$up" "$head" "$DB" "$AGENT_SERVER_REDIS_URL" ;;
esac
