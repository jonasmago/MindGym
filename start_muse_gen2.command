#!/bin/bash
# Double-click to connect an older Muse S (Gen 1 / Gen 2) and stream it to the Mind Gym.
# For the Muse S Athena, use start_muse.command instead.
# Optional: pass a headset name to pick one, e.g. ./start_muse_gen2.command MuseS-1234
cd "$(dirname "$0")"
PY=.venv-muse-gen2/bin/python
if [ ! -x "$PY" ]; then
  echo "The Muse connection tool is not installed (.venv-muse-gen2 is missing)."
  exit 1
fi
echo "Looking for your Muse. Make sure it is on and the Muse phone app is closed."
echo "If the connection drops, it reconnects by itself."
echo
exec "$PY" -u muse_multi.py 1 "$@"
