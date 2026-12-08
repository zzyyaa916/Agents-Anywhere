#!/bin/bash
# Isolated Windows-acceptance Server on the ARM host (tokyo-arm-01).
#   - dedicated PG database (password auth via a 0600 passfile), dedicated Redis DB + prefix
#   - random signing secret in a 0600 file, loopback listener only (reach it through SSH -L)
# usage: windows_test_server.sh start|stop|status|account|teardown
#   account   creates the single test account once (setup token read from Redis, never printed)
#             and writes {serverUrl,email,password} to the DSH-only handoff file
#   teardown  stop, drop the database, delete Redis keys, the secret and the handoff file
set -euo pipefail
SELF=$(readlink -f "$0")
W=$(cd "$(dirname "$SELF")/../.." && pwd)
D=${AA_WIN_DIR:-/tmp/aa-claude-int/winsrv}; PORT=${AA_WIN_PORT:-56541}
PG=${AA_WIN_PG:-postgresql://aa@127.0.0.1:56501}; DB=aa_win_accept_test
export PGPASSFILE=${AA_WIN_PGPASSFILE:-$HOME/.aa-int-secrets/pgpass-aa}
REDIS=${AA_WIN_REDIS:-redis://127.0.0.1:56502/8}; PREFIX=aa-win-accept
HANDOFF=${AA_WIN_HANDOFF:-/home/aa-fork/workspaces/AI项目/服务器探查/.ui-final-claude-tools/handoff-dsh/test-server-account.json}
export AGENT_SERVER_DB_URL="${PG/postgresql:/postgresql+asyncpg:}/$DB"
export AGENT_SERVER_REDIS_URL=$REDIS AGENT_SERVER_REDIS_PREFIX=$PREFIX
export AGENT_SERVER_FILES_LOCAL_ROOT=$D/files TZ=Asia/Shanghai
PY=$W/server/.venv/bin/python
URL="http://127.0.0.1:$PORT"

pg() { $PY -c "import asyncio,asyncpg,sys
async def m():
  c=await asyncpg.connect('$PG/postgres')
  exists=await c.fetchval('select 1 from pg_database where datname=\$1','$DB')
  if sys.argv[1]=='create' and not exists: await c.execute('CREATE DATABASE \"$DB\"')
  if sys.argv[1]=='drop': await c.execute('DROP DATABASE IF EXISTS \"$DB\" WITH (FORCE)')
  await c.close()
asyncio.run(m())" "$1"; }

case ${1:-status} in
start)
  mkdir -p "$D/files"; chmod 700 "$D"
  [ -s "$D/secret" ] || (umask 077; openssl rand -hex 32 > "$D/secret")
  export AGENT_SERVER_SECRET=$(cat "$D/secret")
  pg create
  (cd "$W/server" && $PY -m agent_server.infra.db.migrations upgrade)
  cd "$W/server"; nohup $PY -m uvicorn agent_server.app:create_app --factory --host 127.0.0.1 --port "$PORT" \
    --no-access-log > "$D/server.log" 2>&1 & echo $! > "$D/pid"
  for _ in $(seq 60); do curl -fsS "$URL/api/v2/auth/config" >/dev/null 2>&1 && break; sleep 1; done
  "$SELF" status ;;
stop)
  [ -f "$D/pid" ] && kill "$(cat "$D/pid")" 2>/dev/null || true; rm -f "$D/pid"; echo stopped ;;
account)
  [ -s "$HANDOFF" ] && { echo "account already provisioned"; exit 0; }
  $PY - "$URL" "$REDIS" "$PREFIX" "$HANDOFF" <<'PYEOF'
import json, os, secrets, sys
import httpx, redis
url, redis_url, prefix, handoff = sys.argv[1:5]
raw = redis.Redis.from_url(redis_url).get(prefix + ':setup-token')
if raw is None:
    sys.exit('no setup token in Redis (Server not started, or an account already exists)')
email, password = 'windows-joint@test.invalid', secrets.token_urlsafe(24)
response = httpx.post(url + '/api/v2/auth/register', timeout=30, json={
    'email': email, 'displayName': 'Windows joint test', 'password': password,
    'setupToken': json.loads(raw)['value']})
if response.status_code != 200:
    sys.exit('registration failed: HTTP %d' % response.status_code)
old = os.umask(0o077)
with open(handoff, 'x', encoding='utf-8') as stream:
    json.dump({'serverUrl': url, 'email': email, 'password': password,
               'note': 'isolated test Server only; deleted by teardown'}, stream)
os.umask(old)
print('test account provisioned (credentials written to the DSH-only handoff file)')
PYEOF
  chmod 600 "$HANDOFF"; setfacl -m u:ai-dsh:r,m::r "$HANDOFF" ;;
teardown)
  "$SELF" stop || true
  pg drop
  $PY -c "import redis,sys
r=redis.Redis.from_url('$REDIS'); keys=list(r.scan_iter('$PREFIX:*'))
print('redis keys removed', r.delete(*keys) if keys else 0)"
  rm -f "$D/secret" "$HANDOFF"; rm -rf "$D/files"; echo "teardown complete" ;;
status)
  pid=$(cat "$D/pid" 2>/dev/null || true)
  up=$(curl -fsS "$URL/api/v2/auth/config" >/dev/null 2>&1 && echo yes || echo no)
  head=$(git -c safe.directory='*' -C "$W" rev-parse HEAD)
  account=$([ -s "$HANDOFF" ] && echo provisioned || echo none)
  printf '{"server":"%s","pid":"%s","healthy":"%s","head":"%s","db":"%s","redis":"%s","prefix":"%s","testAccount":"%s"}\n' \
    "$URL" "$pid" "$up" "$head" "$DB" "$REDIS" "$PREFIX" "$account" ;;
*) echo "usage: $0 start|stop|status|account|teardown" >&2; exit 2 ;;
esac
