#!/bin/bash
# Double-click to connect a Muse and stream it to the Mind Gym.
# Optional: pass one or more headset addresses to skip the search.
cd "$(dirname "$0")"
MUSE=.venv-muse/bin/OpenMuse
if [ ! -x "$MUSE" ]; then
  echo "The Muse bridge is not installed in this folder (.venv-muse is missing)."
  exit 1
fi
if [ -n "$1" ]; then
  ADDR="$*"
else
  echo "Looking for Muse headsets for 10 seconds. Make sure the headset is on"
  echo "and the Muse phone app is closed."
  OUT=$("$MUSE" find 2>&1)
  echo "$OUT"
  ADDR=$(echo "$OUT" | grep -oiE '([0-9A-F]{2}:){5}[0-9A-F]{2}|[0-9A-F]{8}-([0-9A-F]{4}-){3}[0-9A-F]{12}' | sort -u | tr '\n' ' ')
fi
if [ -z "$ADDR" ]; then
  echo
  echo "No Muse found. If macOS asked for Bluetooth permission, allow it and run this again."
  exit 1
fi
echo
echo "Streaming from: $ADDR"
echo "Leave this window open. Press Ctrl+C to stop."
exec "$MUSE" stream --address $ADDR
