#!/bin/bash
# Build an acceptance environment owned entirely by the CALLING account (e.g. ai-dsh):
# its own checkout at the candidate commit, its own CPython 3.12.16 and three venvs
# pinned to the package sets that passed the unified full regression. Nothing is read
# from another AI account's private directories; no permission is widened.
#
#   build:   aa-task-run --class heavy -- bash build_accept_env.sh build <40-hex HEAD> [ENV_DIR]
#   verify:  bash build_accept_env.sh verify [ENV_DIR]      (light; prints env.json path)
#   clean:   bash build_accept_env.sh clean  [ENV_DIR]      (only removes a directory carrying our marker)
#
# Re-running build is safe: an existing complete environment for the same HEAD is
# verified and kept; a failed or different-HEAD one is removed and rebuilt. Exit !=0 on
# any failure; the environment is then left marked incomplete and verify refuses it.
set -euo pipefail
umask 077
ACTION=${1:-}; shift || true
REPO_URL=${AA_ACCEPT_REPO_URL:-https://github.com/zzyyaa916/Agents-Anywhere.git}
PY_VERSION=3.12.16
MARKER=.aa-pr1-accept-env
UV_VERSION=0.13.9   # the uv that built the regression environments
UV=""                # set to the environment's own bootstrapped uv

die() { echo "build_accept_env: $*" >&2; exit 1; }
env_dir() {
  local dir=${1:-$HOME/aa-pr1-accept}
  [[ "$dir" = /* ]] || die "ENV_DIR must be absolute"
  [[ "$(stat -c %U "$(dirname "$dir")" 2>/dev/null)" = "$(id -un)" ]] || die "parent of ENV_DIR must be owned by $(id -un)"
  echo "$dir"
}

verify() {
  local dir=$1
  local UV="$dir/bootstrap/bin/uv"
  [ -x "$UV" ] || { echo "incomplete"; return 1; }
  [ -f "$dir/$MARKER" ] && [ -f "$dir/env.json" ] && grep -q '"complete": true' "$dir/env.json" || { echo "incomplete"; return 1; }
  local head; head=$(sed -n 's/.*"head": "\([0-9a-f]\{40\}\)".*/\1/p' "$dir/env.json")
  [ "$(git -C "$dir/checkout" rev-parse HEAD)" = "$head" ] || { echo "checkout moved"; return 1; }
  [ -z "$(git -C "$dir/checkout" status --porcelain --untracked-files=normal)" ] || { echo "checkout dirty"; return 1; }
  for role in server connector experiments; do
    local py="$dir/venv-$role/bin/python"
    [ "$(stat -c %U "$(readlink -f "$py")")" = "$(id -un)" ] || { echo "$role interpreter not owned by caller"; return 1; }
    [ "$("$py" -c 'import platform;print(platform.python_version())')" = "$PY_VERSION" ] || { echo "$role python version"; return 1; }
    diff <(sort "$dir/checkout/experiments/pr1_integrated/env/$role.lock.txt") \
         <(UV_CACHE_DIR="$dir/cache" "$UV" pip freeze --python "$py" --exclude-editable 2>/dev/null | sort) >/dev/null \
      || { echo "$role packages differ from lock"; return 1; }
  done
  (cd "$dir/checkout/server" && "$dir/venv-server/bin/python" -c 'import agent_server, connector') || { echo "server imports"; return 1; }
  echo "ok"
}

case "$ACTION" in
build)
  HEAD=${1:-}; [[ "$HEAD" =~ ^[0-9a-f]{40}$ ]] || die "usage: build <40-hex HEAD> [ENV_DIR]"
  DIR=$(env_dir "${2:-}")
  if [ -d "$DIR" ]; then
    [ -f "$DIR/$MARKER" ] || die "$DIR exists but is not an acceptance environment; refusing to touch it"
    if grep -q "\"head\": \"$HEAD\"" "$DIR/env.json" 2>/dev/null && [ "$(verify "$DIR")" = ok ]; then
      echo "environment already complete for $HEAD: $DIR/env.json"; exit 0
    fi
    rm -rf -- "$DIR"
  fi
  mkdir -p "$DIR"; touch "$DIR/$MARKER"
  printf '{"complete": false, "head": "%s"}\n' "$HEAD" > "$DIR/env.json"
  export UV_CACHE_DIR="$DIR/cache" UV_PYTHON_INSTALL_DIR="$DIR/python" TMPDIR="$DIR/tmp" UV_NO_CONFIG=1
  mkdir -p "$TMPDIR"
  # Own pinned uv, bootstrapped with the system interpreter (no other account's tools).
  # The system interpreter has no ensurepip; the root-owned shared uv only creates this
  # bootstrap venv and installs the pinned uv into it.
  SHARED_UV=/opt/agents-anywhere-fork-connector/bin/uv
  [ -x "$SHARED_UV" ] && [ "$(stat -c %U "$SHARED_UV")" = root ] || die "shared root-owned uv not available"
  "$SHARED_UV" venv --quiet --python /usr/bin/python3 "$DIR/bootstrap"
  "$SHARED_UV" pip install --quiet --python "$DIR/bootstrap/bin/python" "uv==$UV_VERSION"
  UV="$DIR/bootstrap/bin/uv"
  [ "$("$UV" --version | cut -d' ' -f2)" = "$UV_VERSION" ] || die "uv version mismatch"
  git clone --quiet --no-checkout "$REPO_URL" "$DIR/checkout"
  git -C "$DIR/checkout" checkout --quiet --detach "$HEAD"
  [ "$(git -C "$DIR/checkout" rev-parse HEAD)" = "$HEAD" ] || die "checkout is not $HEAD"
  "$UV" python install --quiet "$PY_VERSION"
  PY=$("$UV" python find --python-preference only-managed "$PY_VERSION")
  [[ "$PY" = "$DIR"/* ]] || die "interpreter $PY is outside the environment"
  C="$DIR/checkout"
  for role in server connector experiments; do
    "$UV" venv --quiet --python "$PY" "$DIR/venv-$role"
    "$UV" pip install --quiet --python "$DIR/venv-$role/bin/python" --no-deps -r "$C/experiments/pr1_integrated/env/$role.lock.txt"
  done
  # Editable project installs exactly as in the regression environment (no dependency resolution).
  "$UV" pip install --quiet --no-deps --python "$DIR/venv-server/bin/python" -e "$C/connector"   # agent_server runs from server/, as in the regression
  "$UV" pip install --quiet --no-deps --python "$DIR/venv-connector/bin/python" -e "$C/connector"
  "$UV" pip install --quiet --no-deps --python "$DIR/venv-experiments/bin/python" -e "$C/connector"
  rm -rf "$TMPDIR"
  cat > "$DIR/env.json" <<JSON
{"complete": true, "head": "$HEAD", "user": "$(id -un)", "python": "$PY_VERSION",
 "root": "$C",
 "AA_JOINT_ORACLE_ROOT": "$C",
 "AA_JOINT_SERVER_PYTHON": "$DIR/venv-server/bin/python",
 "AA_JOINT_CONNECTOR_PYTHON": "$DIR/venv-connector/bin/python",
 "experimentsPython": "$DIR/venv-experiments/bin/python",
 "locks": {"server": "$(sha256sum "$C/experiments/pr1_integrated/env/server.lock.txt" | cut -c1-64)",
           "connector": "$(sha256sum "$C/experiments/pr1_integrated/env/connector.lock.txt" | cut -c1-64)",
           "experiments": "$(sha256sum "$C/experiments/pr1_integrated/env/experiments.lock.txt" | cut -c1-64)"}}
JSON
  [ "$(verify "$DIR")" = ok ] || { sed -i 's/"complete": true/"complete": false/' "$DIR/env.json"; die "verification failed after build"; }
  echo "environment ready: $DIR/env.json" ;;
verify)
  DIR=$(env_dir "${1:-}"); r=$(verify "$DIR") || true; echo "$r"; [ "$r" = ok ] ;;
clean)
  DIR=$(env_dir "${1:-}")
  [ -d "$DIR" ] || { echo "nothing to clean"; exit 0; }
  [ -f "$DIR/$MARKER" ] || die "$DIR is not an acceptance environment; refusing to delete"
  rm -rf -- "$DIR"; echo "removed $DIR" ;;
*) die "usage: build <HEAD> [ENV_DIR] | verify [ENV_DIR] | clean [ENV_DIR]" ;;
esac
