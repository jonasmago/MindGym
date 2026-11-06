# Mind Gym

Live brain-signal games. Headsets stream over LSL into one hub, which computes
markers and synchrony and serves the visuals to any browser.

## Start (Mac)

Double-click `start.command`. The first run installs what it needs (requires
Python 3.10+), then opens the visuals with two fake Muse headsets.

Or from a terminal:

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    .venv/bin/python hub.py --sim 2 --open

Other devices on the same WiFi can open the address the hub prints.

## Pieces

- `muse_sim.py`  fake Muse headsets (4 channels, 256 Hz, over LSL) with knobs
  for alpha strength per player and coupling between players.
- `hub.py`  finds every LSL EEG stream, computes band powers, complexity (LZC)
  and pairwise alpha synchrony on a shared clock, and serves the page.
- `index.html`  the visuals (WebGL): galaxy, aurora, tug of war, synchrony, kaleidoscope. Keys 1-5 switch visual, F toggles full screen.

## Using real headsets

Start any tool that publishes the Muse as an LSL stream of type `EEG`
(for example muse-lsl or BlueMuse), then run `python hub.py` without `--sim`.
The hub picks up every such stream automatically. Odd-numbered headsets form
team A, even-numbered team B.

## Known gaps

- Calibration (the Calibrate button, 30 s) is per headset and is lost when the
  hub restarts or a headset reconnects. Uncalibrated headsets use fixed ranges.
- The complexity marker barely responds to the simulator and needs tuning on real data.
- Not yet tested with a real Muse.
