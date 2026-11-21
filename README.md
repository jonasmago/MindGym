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

- `hub.py`  finds every LSL EEG stream, computes band powers, complexity (LZC),
  synchrony between headsets and between the electrodes of one headset, and
  serves the page.
- `layouts.py`  electrode names, 3D positions and marker channels per device.
- `muse_sim.py`  fake headsets for working without hardware: Muses
  (`--sim N`) and a 32-channel Enobio (`--sim-enobio`).
- `index.html`  the visuals (WebGL): galaxy, aurora, tug of war, synchrony,
  brain, network, signal check, kaleidoscope. Number keys switch visual, F toggles full
  screen, M toggles the metric bars.

The **Brain** visual draws a fibre-tract brain with the electrodes on it. Bright
bonds are synchrony between electrode pairs in the chosen band (the 45 strongest),
and electrodes glow with band strength. **Network** shows the same thing from
above: a grey brain, one node per electrode, lines between synchronised pairs.
The brain shapes and background fibres are drawn for looks, not taken from a scan.

**Simulate** (bottom panel) works without any headset: Random drifts by itself,
Cursor lets the pointer drive the two levels. While it is on, the hub runs a fake
32-channel headset so Brain and Network have data.

## Using real headsets

Run `python hub.py` without `--sim`. The hub picks up every LSL stream of type
`EEG` on the network, at whatever sampling rate it has. Odd-numbered headsets
form team A, even-numbered team B.

- **Muse**: start a tool that publishes it over LSL (for example muse-lsl or
  BlueMuse). The hub uses the two behind-the-ear channels.
- **Neuroelectrics Enobio 32**: in NIC2, connect the device, load the `MindGym`
  protocol (LSL Server on, outlet name `Enobio32`). The hub uses the ten
  posterior channels of the standard 32 array and skips any that are saturated
  or too noisy.

Channel choices per device live in `LAYOUTS` at the top of `hub.py`.

## Known gaps

- Calibration (the Calibrate button, 30 s) is per headset and is lost when the
  hub restarts or a headset reconnects. Uncalibrated headsets use fixed ranges.
- The complexity marker barely responds to the simulator and needs tuning on real data.
- Not yet tested with a real Muse, or with the Enobio cap on a head.
