#!/bin/bash
# Run the complete DSH plugin check (typecheck, build, check:build, all unit + integration
# tests; 262 on the unified Linux regression) inside the CALLING account's own acceptance
# environment built by build_accept_env.sh. Nothing from another account is used.
#
#   aa-task-run --class heavy -- bash <env>/checkout/experiments/pr1_integrated/run_dsh_plugin_tests.sh [ENV_DIR] [OUT_DIR]
#
# Prerequisites (owned by the caller): ENV_DIR from build_accept_env.sh (verify == ok),
# ~/.pgpass with the aa_joint entry (0600), Node 24.21.0 at /opt/node24 (root-owned, shared).
# Effects: the regression's uv locks are placed at connector/uv.lock and server/uv.lock
# (both gitignored, so the checkout stays clean); uv/Corepack/Yarn caches live in ENV_DIR;
# node_modules and project .venv directories are created inside the caller's checkout.
set -euo pipefail
umask 077
ENV_DIR=${1:-$HOME/aa-pr1-accept}
OUT=${2:-$HOME/.cache/aa-dsh-plugin/$(date +%Y%m%dT%H%M%S)}
C="$ENV_DIR/checkout"
HERE=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
die() { echo "run_dsh_plugin_tests: $*" >&2; exit 1; }

[ "$(bash "$HERE/build_accept_env.sh" verify "$ENV_DIR" | tail -n 1)" = ok ] || die "acceptance environment not verified"
NODE=/opt/node24/bin/node
[ "$("$NODE" -v)" = v24.21.0 ] || die "Node 24.21.0 required"
PASSFILE=${PGPASSFILE:-$HOME/.pgpass}
[ -f "$PASSFILE" ] && [ "$(stat -c %a "$PASSFILE")" = 600 ] || die "~/.pgpass (0600, aa_joint) required"
mkdir -p "$OUT" "$ENV_DIR/corepack" "$ENV_DIR/yarn-cache" "$ENV_DIR/tmp"

install -m 600 "$C/experiments/pr1_integrated/env/connector.uv.lock" "$C/connector/uv.lock"
install -m 600 "$C/experiments/pr1_integrated/env/server.uv.lock" "$C/server/uv.lock"

export PATH="/opt/node24/bin:$ENV_DIR/bootstrap/bin:/usr/local/bin:/usr/bin:/bin"
export COREPACK_HOME="$ENV_DIR/corepack" YARN_CACHE_FOLDER="$ENV_DIR/yarn-cache"
export UV_CACHE_DIR="$ENV_DIR/cache" UV_PYTHON_INSTALL_DIR="$ENV_DIR/python" UV_PYTHON=3.12.16
export UV_PYTHON_PREFERENCE=only-managed TMPDIR="$ENV_DIR/tmp" TZ=Asia/Shanghai PGPASSFILE="$PASSFILE"
export AA_TEST_PYTHON="$ENV_DIR/venv-connector/bin/python"
export AGENT_SERVER_TEST_DB_URL=postgresql+asyncpg://aa_joint@127.0.0.1:56501/aa_joint_test_int

{
  echo "user=$(id -un) head=$(git -C "$C" rev-parse HEAD) node=$("$NODE" -v) uv=$(uv --version) start=$(date -Is)"
  echo "connector.uv.lock=$(sha256sum "$C/connector/uv.lock" | cut -c1-64) server.uv.lock=$(sha256sum "$C/server/uv.lock" | cut -c1-64)"
} > "$OUT/meta"
set +e
# Warm the exact uv environments the plugin's probes use (pinned by the locks above), so a
# first run in a fresh environment does not spend a test's 60 s limit downloading ~350 MB.
(cd "$C/connector" && timeout 1200 uv run --frozen python -c 'import connector') > "$OUT/warm-connector.log" 2>&1
echo "warm-connector exit=$?" >> "$OUT/meta"
(cd "$C/server" && timeout 1200 uv run --with-editable ../connector python -c 'import agent_server, connector') > "$OUT/warm-server.log" 2>&1
echo "warm-server exit=$?" >> "$OUT/meta"
cd "$C/dsh-bridge-next"
corepack yarn install > "$OUT/yarn-install.log" 2>&1; echo "yarn-install exit=$?" >> "$OUT/meta"
corepack yarn check > "$OUT/dsh-check.log" 2>&1; rc=$?
set -e
echo "dsh-check exit=$rc" >> "$OUT/meta"
grep -E '^ℹ (tests|pass|fail|skipped) ' "$OUT/dsh-check.log" >> "$OUT/meta" || true
echo "end=$(date -Is)" >> "$OUT/meta"
(cd "$OUT" && sha256sum meta warm-connector.log warm-server.log yarn-install.log dsh-check.log > SHA256SUMS)
[ -z "$(git -C "$C" status --porcelain --untracked-files=normal)" ] || echo "WARNING: checkout not clean after the run" >> "$OUT/meta"
cat "$OUT/meta"
exit "$rc"
