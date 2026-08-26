#!/usr/bin/env sh
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if command -v python3 >/dev/null 2>&1; then
  exec python3 -B "$SCRIPT_DIR/adviser.py" "$@"
fi
exec python -B "$SCRIPT_DIR/adviser.py" "$@"
