#!/bin/bash
# Double-click to connect two Muse headbands for Tug of war and Synchrony.
# Close start_muse_gen2.command first: this connects both headbands itself.
cd "$(dirname "$0")"
PY=.venv-muse-gen2/bin/python
if [ ! -x "$PY" ]; then
  echo "The Muse connection tool is not installed (.venv-muse-gen2 is missing)."
  exit 1
fi
echo "Looking for 2 Muse headbands. Turn both on and close the Muse app on every phone."
echo
exec "$PY" -u muse_multi.py "${1:-2}"
