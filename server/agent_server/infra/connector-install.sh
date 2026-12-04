#!/usr/bin/env bash
set -euo pipefail
umask 077
token=''
while [ "$#" -gt 0 ]; do
  case "$1" in
    --token) [ "$#" -ge 2 ] || exit 2; token="$2"; shift 2 ;;
    *) echo 'Unknown installer argument' >&2; exit 2 ;;
  esac
done
[[ "$token" =~ ^[A-Za-z0-9_-]{43}$ ]] || { echo 'A valid enrollment token is required' >&2; exit 2; }
export AA_CONNECTOR_PROFILE=fork
export AGENT_CONNECTOR_DATA_DIR="$HOME/.agents-anywhere-fork/connector"
export UV_TOOL_DIR="$AGENT_CONNECTOR_DATA_DIR/tools"
export UV_TOOL_BIN_DIR="$AGENT_CONNECTOR_DATA_DIR/bin"
if [ -f "$AGENT_CONNECTOR_DATA_DIR/connector.json" ]; then
  echo 'This device already has a Connector configuration; enrollment stopped.' >&2
  exit 1
fi
mkdir -p "$AGENT_CONNECTOR_DATA_DIR"
if command -v uv >/dev/null 2>&1; then
  uv_bin="$(command -v uv)"
else
  curl -fsSL https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL="$AGENT_CONNECTOR_DATA_DIR/uv" sh
  uv_bin="$AGENT_CONNECTOR_DATA_DIR/uv/uv"
fi
"$uv_bin" tool install --python 3.12 __AA_WHEEL__
"$UV_TOOL_BIN_DIR/anywhere-cli" enroll --server __AA_SERVER__ --token "$token" --no-start
unset token
nohup "$UV_TOOL_BIN_DIR/anywhere-cli" start >"$AGENT_CONNECTOR_DATA_DIR/connector.log" 2>&1 </dev/null &
echo 'Connector registered and starting. Return to Devices to name it.'
