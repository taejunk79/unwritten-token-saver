#!/usr/bin/env bash
# Run the plugin's automated tests. Your real ~/.claude records are never touched.
cd "$(dirname "$0")/.." || exit 1
exec bash scripts/run-py.sh -m unittest discover -s tests -v
