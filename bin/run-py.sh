#!/usr/bin/env bash
# Run a Python script with the right Python for the operating system.
# Windows: py -3 (Python launcher), then macOS and Linux: python3, and last: python.
# Standard input and arguments pass through unchanged. UTF-8 output is turned on so text does not break.
export PYTHONIOENCODING="${PYTHONIOENCODING:-utf-8}"
if command -v py >/dev/null 2>&1; then
  exec py -3 "$@"
elif command -v python3 >/dev/null 2>&1; then
  exec python3 "$@"
elif command -v python >/dev/null 2>&1; then
  exec python "$@"
fi
echo "unwritten-token-saver: no Python found (tried py, python3, python)." >&2
exit 127
