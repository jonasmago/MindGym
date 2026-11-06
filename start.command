#!/bin/bash
# Double-click to start the Mind Gym with two fake Muse headsets.
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "First run: installing (takes a minute)..."
  python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt
fi
.venv/bin/python hub.py --sim 2 --open
