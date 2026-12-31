# Mind Gym

<p align="center">
  <img src="docs/brain.gif" width="49%" alt="A 3D fibre-tract brain with glowing bonds between electrodes">
  <img src="docs/galaxy.gif" width="49%" alt="A cloud of 150,000 points gathering into a spiral galaxy">
</p>
<p align="center"><sub>Left: synchrony between electrodes, drawn as bonds through a fibre-tract brain.
Right: 150,000 points gather into a galaxy as a brain rhythm strengthens. Both recorded from the app running on simulated data.</sub></p>

Live brain-signal games and visuals. EEG headsets stream over
[LSL](https://labstreaminglayer.org) into one local hub, which computes markers
and synchrony and serves the visuals to any browser on the network.

Supported so far: **Neuroelectrics Enobio 32** and **Muse S Athena**, several at
once, plus a built-in simulator so you can run everything with no hardware.

Developed and tested on macOS (Apple silicon). The Python code is not
Mac-specific, but the `.command` launchers are, and nothing has been tried on
Windows or Linux.

## Quick start (no hardware needed)

Requires Python 3.10 or newer.

    git clone https://github.com/jonasmago/MindGym.git
    cd MindGym
    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/python hub.py --open

On a Mac you can double-click `start.command` instead; it does the same and
installs on first run.

The page opens at <http://localhost:8765>. With no headset it says "Waiting for
headsets": set **Simulate** (bottom panel) to *Random* or *Cursor* to see
everything working. Other devices on the same WiFi can open the address the hub
prints in the terminal.

To open straight into a demo, use
<http://localhost:8765/?simulate=random&bars#brain>.

## Connecting a Neuroelectrics Enobio

1. Install **NIC2** from the
   [Neuroelectrics software page](https://www.neuroelectrics.com/products/research/software)
   and connect the headset (USB is the simplest).
2. In NIC2, create a protocol once: *Add new protocol*, electrode array
   *Standard Array 32*, one step of any duration, then *Finish and save*.
3. Open that protocol's **Settings** and switch **LSL Server** on. LSL is off by
   default since NIC 2.1.0. Any outlet name works.
4. *Load protocol*. NIC2 now publishes the EEG as an LSL stream and the hub
   picks it up within a few seconds.

Notes:

- The hub assumes NIC2's channel order for the standard 32 array. If you move
  electrodes to other positions, update the 32-channel entry in `layouts.py`.
- NIC2 2.1.4.4 on macOS is an Intel build that runs under Rosetta.
- If NIC2 loses the device, its stream stays advertised but stops answering.
  The hub reports it as "not answering" and retries; reconnect in NIC2.

## Connecting a Muse S Athena

The Muse is bridged to LSL by
[OpenMuse](https://github.com/DominiqueMakowski/OpenMuse), which needs
**Python 3.12 or newer**. It lives in its own environment, `.venv-muse`, so it
does not disturb the hub's:

    python3.12 -m venv .venv-muse
    .venv-muse/bin/pip install https://github.com/DominiqueMakowski/OpenMuse/archive/refs/heads/main.zip

(No Python 3.12? `pip install uv && uv venv --python 3.12 .venv-muse` fetches one.)

Then, with the headset on and the Muse phone app closed:

    ./start_muse.command

It searches for 10 seconds and starts streaming. Run it from a normal terminal
(or double-click it): macOS ties Bluetooth permission to the launching app, and
asks the first time. To skip the search, pass the address:
`./start_muse.command <address>`. Several addresses stream several headbands.

The hub reads the channel names from the stream, keeps TP9, AF7, AF8 and TP10,
and ignores the four auxiliary inputs.

## Using it

![The Mind Gym app: views along the top, controls along the bottom, metric bars on the right](docs/app.png)

<sub>The Brain view on simulated data, with the metric bars open.</sub>

Top bar: the views. Hover a button for a description. Number keys switch view,
**F** is full screen (controls hide until the cursor is near them), **M** toggles
the metric bars. **Clean view** (or **H**) hides every button, label and panel so only
the visual is left; **H** or **Esc** brings them back, and `?clean` in the address
starts that way.

| View | What it shows |
|---|---|
| Galaxy, Aurora, Kaleidoscope | Ambient visuals driven by the chosen marker |
| Sound galaxy | The galaxy driven by the microphone, drawn brighter for a projector. No headset needed |
| Tug of war | The side holding the higher marker pulls the orb. Has an orb-speed slider and a reset button |
| Synchrony | Two headsets: phase locking between them |
| Brain | 3D fibre-tract brain; bright bonds are synchrony between electrode pairs |
| Network | The same bonds on a brain from above, from the side, and on a ring grouped by lobe |
| Raw signal | Every channel of one headset as a live trace |
| Signal check | Raw alpha and muscle readings, plus a guided 45-second test (eyes open, closed, clench, relax) saved to `recordings/` |

Bottom panel:

- **Marker**: alpha, theta, beta, delta or gamma power, or complexity (LZC).
- **Calibration**: *Auto* (the default) scores each headset against its own
  last 90 seconds, so its usual level sits at 0.5 with no button to press. It
  starts after 8 seconds of clean signal and resets when a headset has been off
  for 15 seconds, so the next wearer gets their own baseline. Because the
  baseline follows the wearer, a state held for minutes drifts back to the
  middle: Auto rewards change, not level. *Manual* brings back the Calibrate
  button, which records a fixed 10-second baseline. Either way, each device is
  normalised on its own, which is what makes different devices and people
  comparable.
- **Sound when idle**: while no headset has a clean signal, every view follows
  the microphone instead, and switches back when someone puts a headset on.
- **Simulate**: run without hardware.
- **Metric bars**: every marker's current level, for understanding the visuals.

With one headset the app is in single-player mode: a second marker stands in
for the second player, and Tug of war is you against your own baseline. With
two or more, headsets are sorted by name and alternate between side A and
side B.

You can link straight to a view, for example
<http://localhost:8765/#tug-of-war>.

## How it works

- `hub.py`  discovers every LSL stream of type `EEG`, at any sampling rate.
  Each channel is band-limited to 1-45 Hz with 50/60 Hz notches; saturated,
  flat or noisy channels are dropped. It computes band powers, LZC, phase
  locking between headsets on a shared LSL clock, and phase locking between
  the electrodes of one headset, then pushes results to the page over a
  websocket ten times a second.
- `layouts.py`  electrode names, approximate 3D positions, and which channels
  the markers use per device (Enobio: ten posterior sites; Muse: TP9 and TP10).
- `muse_sim.py`  fake headsets: Muses (`hub.py --sim N`) and a 32-channel
  Enobio (`hub.py --sim-enobio`, or the Simulate control).
- `index.html`  the whole front end in one file (WebGL2 and canvas, no build step).

Adding a device: if its LSL stream labels its channels with standard 10-10
names, it works as is. Otherwise add an entry to `LAYOUTS` in `layouts.py`,
keyed by channel count.

## Limitations

- Manual calibration is kept in memory: it is lost when the hub restarts or a
  headset reconnects.
- "Worn" is judged only by signal quality. A headset lying on a table can pass
  as worn if its electrodes happen to pick up quiet noise.
- Synchrony between Bluetooth headsets is trustworthy for slow rhythms only;
  the unknown per-device delay shifts the phase angle but not the locking
  score.
- The brain shapes and background fibres in Brain and Network are drawn for
  looks, not taken from a scan, and bond curves are not anatomical pathways.
- The quality thresholds were tuned on one Enobio with dry electrodes and one
  Muse. Expect to adjust `MIN_SD`, `MAX_SD` and the marker `RANGES` in `hub.py`.
- LZC is an uncalibrated placeholder.
