#!/usr/bin/env bash
# Run a Python script with the right Python for the operating system.
# Tries py -3 (Windows launcher), then python3, then python, and uses the first one that actually
# starts Python 3. A candidate that is installed but broken is skipped. Once the script itself runs,
# its exit code is returned as is: a failing script is never rerun with another Python.
# Standard input and arguments pass through unchanged. UTF-8 output is turned on so text does not break.
export PYTHONIOENCODING="${PYTHONIOENCODING:-utf-8}"
CHECK='import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)'
if command -v py >/dev/null 2>&1 && py -3 -c "$CHECK" >/dev/null 2>&1 </dev/null; then
  exec py -3 "$@"
fi
for cand in python3 python; do
  if command -v "$cand" >/dev/null 2>&1 && "$cand" -c "$CHECK" >/dev/null 2>&1 </dev/null; then
    exec "$cand" "$@"
  fi
done
echo "unwritten-token-saver: no working Python 3 found (tried py -3, python3, python)." >&2
exit 127
