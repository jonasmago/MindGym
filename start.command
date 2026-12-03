#!/bin/bash
# Double-click to start the Mind Gym hub and open the visuals.
# Headsets are picked up automatically; use the Simulate button if you have none.
cd "$(dirname "$0")"
# On Apple-silicon Macs, always run natively, even when started from an Intel shell.
RUN=""
[ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ] && RUN="arch -arm64"
if [ ! -d .venv ]; then
  echo "First run: installing (takes a minute)..."
  $RUN python3 -m venv .venv && $RUN .venv/bin/pip install -q -r requirements.txt
fi
$RUN .venv/bin/python hub.py --open "$@"
