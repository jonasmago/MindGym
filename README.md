# Mind Gym

[Try the two-player simulation on Ideaflow.io](https://www.ideaflow.io/mindgym) without a headset.

[Research notes](docs/research/README.md) cover eye gazing, interbrain synchrony and proposed experiments on work rhythms.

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

    git clone --branch jacob/galaxy-audio https://github.com/jonasmago/MindGym.git
    cd MindGym
    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/python hub.py --open

If you downloaded the source ZIP, extract it and open the extracted folder instead of cloning.
On a Mac you can double-click `start.command` instead; it does the same and
installs on first run.

The [homepage](http://localhost:8765/) opens with a simulated galaxy. Drag
the slider or choose **Try a demo**. Open a live view with **Open Galaxy**.
Use the Mind Gym link at the top left of a game to return home. Other devices
on the same WiFi can open the address the hub prints in the terminal.

Version 1.16 adds the [roadmap](http://localhost:8765/roadmap) and serves
the game interface at `/play`. Previous links such as `/#practice` still
open the corresponding view. The homepage and roadmap do not subscribe to
headset data. Run `python3 smoke_home.py http://localhost:8765` with Playwright
and Chromium against the running hub. The test uses a mock WebSocket.
The local recovery launcher uses port 8876 instead of 8765.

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

## Connecting an older Muse (Muse S Gen 1 / Gen 2, Muse 2)

OpenMuse only supports the Athena. Older headbands use
[muselsl](https://github.com/alexandrebarachant/muse-lsl) instead:

    uv venv --python 3.12 .venv-muse-gen2
    uv pip install --python .venv-muse-gen2/bin/python muselsl "bitstring<5"

(`bitstring` 5 breaks muselsl 2.5.3.) Then run `./start_muse_gen2.command` for one
headband, or `./start_two_muses.command` for two.

## Using it

![The Mind Gym app: views along the top, controls along the bottom, metric bars on the right](docs/app.png)

<sub>The Brain view on simulated data, with the metric bars open.</sub>

Top bar: the views. Hover a button for a description. Number keys switch view,
**F** is full screen (controls hide until the cursor is near them), **M** toggles
the metric bars.

| View | What it shows |
|---|---|
| Galaxy | With two or more headsets, one galaxy per side, side by side (blue left, mint right), each following only its own side's marker. With one headset, a single galaxy |
| Aurora, Kaleidoscope | Ambient visuals driven by the chosen marker |
| Tug of war | Choose Twin galaxies or Classic field. The orb moves toward the stronger side. Calibrate first. |
| Synchrony | Two headsets: how far both are above their own rest at the same time. Below it, two measures compared with chance: rising and falling together, and phase locking (experimental) |
| Brain | 3D fibre-tract brain; bright bonds are synchrony between electrode pairs |
| Network | The same bonds on a brain from above, from the side, and on a ring grouped by lobe |
| Raw signal | Every channel of one headset as a live trace |
| Signal check | Raw alpha and muscle readings, plus a guided 45-second test (eyes open, closed, clench, relax) saved to `recordings/` |

Bottom panel:

- **Marker**: alpha, theta, beta, delta or gamma power, or complexity (LZC).
- **Calibrate**: choose Eyes open or Eyes closed to match how you will play.
  Each player gets a separate resting level of 0.5. Calibrate before Tug of war.
- **Simulate**: run without hardware.
- **Metric bars**: every marker's current level, for understanding the visuals.

With one headset the app is in single-player mode: a second marker stands in
for the second player, and Tug of war is you against your own baseline. With
two or more, headsets are sorted by name and alternate between side A and
side B.

You can link straight to a view, for example
<http://localhost:8765/#tug-of-war>.

## Headset status and battery (1.5)

OpenMuse can send both streams with `OpenMuse stream --address <address> --sensors EEG BATTERY`.
The hub matches each Muse battery stream to the EEG stream with the same device ID.
The indicator shows the battery percentage on every screen. A dash means the hub
has no reading. “Last” marks a disconnected headset or a reading older than 75 seconds.
The hub keeps the last percentage in memory until restart. The low charge highlight
starts at 15%. Signal quality and battery level are independent.

To check, open `/#tug-of-war` with two streaming headsets in Auto. Turn off one.
Check that its indicator says Reconnecting and shows the last charge. Reconnect it
and check that the next battery update restores the live percentage.

## Choosing players (1.11)

A saved name never creates a disconnect warning. Open **Headsets** to see
standby devices, offline labels and their last known charge.

- **Auto** follows clean signals. In Galaxy, a second player joining a solo
  view needs two seconds of clean contact. After 20 seconds together the pair
  gets a 90-second reconnect window. The remaining galaxy keeps responding.
  Choose **Continue solo** to pin the remaining headset immediately.
- **Together** waits for at least two players until you change the selection.
  Co-op and Synchrony always require two. **Solo Galaxy** leaves the pair
  view. A calibrated two-player Tug match waits for its partner without a
  timeout, preserving the score.
- **Solo** pins one device. Brain, Network, Raw signal and Signal check
  display one device at a time. The selected device stays visible even if
  its signal drops. A poor fit and a dropped connection have separate labels.
- **Demo** ignores live headset status. Auto infers participants only from
  the current page session. Explicit Solo and Together choices survive reloads
  in the same tab.

Run `python smoke_players.py` with Playwright and Chromium available to
exercise these transitions using synthetic data without a hub or headsets.


In Tug of War, open **Players** and select **Solo** for the headset you want.
The game starts a fresh round against your baseline and keeps your calibration.
This tab remembers your choice across reloads. Choose **Auto** to include both players again.

To test, select the second headset while the first has poor contact. Check that the
round continues when the first disconnects or returns. Disconnect the selected
headset and check that play pauses until it returns or you change the selection.

## Playing with sound (1.1)

Open `/#tug-of-war`. Use **Headsets** to name each stream in this browser.
Names do not reorder players. Check each sensor before calibration. A check
means the game accepts that channel, not that the headset measured impedance.
If both ear channels fail, the game can use the forehead channels instead.
Recalibrate after a major fit change.

**Twin galaxies** shows each side's level, with rest at 50. The center readout
shows progress from center to goal. The lower arrow shows the current pull.
These can point in opposite directions when a player stages a comeback.
In solo play the left side is yours and the right stays at 50.
Use the field menu to switch to Classic without resetting the score.

Sound starts off. The Sound menu includes volume and a guide for each view.

- **Tones** keeps the original side tones, moving hum and goal chime in Tug of war.
- **Compass** plays low taps on the left, a middle note at center and high taps
  on the right. Taps accelerate toward either goal. Pitch also works in mono.
- In paired visualizers, Tones follows level with loudness and Compass with pitch.
  Synchrony uses the shared level. Brain and Network follow the displayed
  headset's marker. Diagnostic views mute this feedback.

### Solo sound (1.20)

Open [Solo Galaxy](http://localhost:8876/play?simulate=solo#galaxy) and
choose **Sound**. Move **Solo level** from 0 to 100. Rest is 50. Choose
**Simulate → Off** to return to the headset. For two connected headsets,
select one under **Players** to hear just that player.

| Sound | What happens as the selected marker increases |
|---|---|
| Tones | A continuous tone glides down an octave with the default Lower setting. |
| Pulse | Tick spacing grows from 0.36 to 1.44 seconds. |
| Compass | Tick spacing shrinks from 1.44 to 0.36 seconds. |
| Even taps | Tick spacing stays at 0.72 seconds. |

**Pitch** is independent of tick speed. Lower is the default. Higher reverses
it and Fixed removes pitch changes. Tones with Fixed uses the original
volume feedback. Even taps with Higher recreates the original solo Compass.
The browser remembers pitch direction and starts muted. Pitch follows the
selected marker level, usually alpha power. It does not measure meditation depth.

Solo audio applies to Galaxy, Aurora, Kaleidoscope, Brain and Network.
The solo slider works in the first three. Tug of war and paired games keep
their own cues. Run `python3 smoke_sound.py` with Playwright and Chromium
to verify tuning, tick direction, muting and stereo recovery.

Smoke check without hardware on a separate hub: open
`/?simulate=cursor#tug-of-war`. Move bottom right for a strong left player,
then top left for a strong right player. Check the pull reverses before the
orb crosses center. Switch fields and sound modes. Turn simulation off and
check play pauses without a signal.

## How it works

- `hub.py`  discovers every LSL stream of type `EEG`, at any sampling rate.
  Each channel is band-limited to 1-45 Hz with 50/60 Hz notches; saturated,
  flat or noisy channels are dropped. It computes band powers, LZC, chance-corrected
  synchrony between headsets on a shared LSL clock, and phase locking between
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

- Calibration is kept in memory: it survives a headset dropping out and returning, but
  not a restart of the hub. Recalibrate if the headband was moved.
- Synchrony says that two signals changed together, not that two brains communicate:
  a shared cause, such as closing the eyes together, also counts. "Rising and falling
  together" finds strong links only.
- Phase locking between Bluetooth headsets is trustworthy for slow rhythms only;
  the unknown per-device delay shifts the phase angle but not the locking
  score.
- The brain shapes and background fibres in Brain and Network are drawn for
  looks, not taken from a scan, and bond curves are not anatomical pathways.
- The quality thresholds were tuned on one Enobio with dry electrodes and one
  Muse. Expect to adjust `MIN_SD`, `MAX_SD` and the marker `RANGES` in `hub.py`.
- LZC is an uncalibrated placeholder.

## Co-op games (1.7)

Open [Co-op](http://localhost:8765/#co-op) and use the bottom-left game
menu. Choose **Demo** for two automatic players, or open the links below.
Demo runs in the browser, loops after each win and keeps live scores separate.
**Exit demo** returns to live input. Use Auto in Players, fit both headsets
and calibrate. The white ticks mark each player's resting level.

| Game demo | How to score |
| --- | --- |
| [Big Dipper](http://localhost:8765/?demo&game=dipper#co-op) | Light a star every two cumulative seconds above rest together. |
| [Duet](http://localhost:8765/?demo&game=duet#co-op) | Each marker plays a voice. Rise together to add harmony. |
| [Tree of Life](http://localhost:8765/?demo&game=tree#co-op) | The left player grows roots and the right grows branches. Together they grow blossoms. |
| [Telepathy](http://localhost:8765/?demo&game=match#co-op) | Keep the displayed marker levels within ten points, even below rest. This compares levels, not thoughts. |
| [Resonance Hoop](http://localhost:8765/?demo&game=hoop#co-op) | Rise above rest together to lift the ball. Match within ten points for a boost. Gravity lets it drift down during dips. |

Each game needs 14 seconds of shared progress. A hoop boost multiplies
progress by 1.8. Poor contact and disconnects freeze play even with gravity.
For larger groups the meters show team averages. Everyone must exceed rest
for shared elevation. Switching games preserves progress within the tab.
Reset game clears one game. Changing the marker clears all games.

Select **Sound → Tones** for left and right feedback, a shared tone during
progress and milestone chimes. Compass adds taps. Choosing Duet from the
menu turns sound on. Direct links start silent until you enable sound.

For a smoke test open [Cursor mode](http://localhost:8765/?simulate=cursor#co-op).
Move to the upper right to charge, then upper left to pause. Test gravity
in Hoop. Match the levels in Telepathy by moving along the diagonal from
bottom left to top right. Check the win, reset and demo controls.

### Original and V2 (1.8)

Use the Original / V2 switch next to the game menu. The tab remembers
progress separately for each version. V2 smooths the two team levels over
roughly half a second. Meters show those levels on a 0–100 scale.
The rules above describe Original. Try these V2 demos with Sound → Tones.

| Game | V2 demo | Goal and audio cues |
| --- | --- | --- |
| Big Dipper | [Aurora Dipper](http://localhost:8765/?demo&game=dipper&v=2#co-op) | The lower level sets the charge and shimmer rate. Dips drain only the unfinished star. |
| Duet | [Slow Canon](http://localhost:8765/?demo&game=duet&v=2#co-op) | Rise above rest and match within 10 points. Listen for an octave and earn seven musical layers. |
| Tree of Life | [Sap Rising](http://localhost:8765/?demo&game=tree&v=2#co-op) | A stereo pulse identifies the leader. During each four-second turn, the leader must exceed 52 while the partner holds 40–60 for two cumulative seconds. Success advances one step and failure costs one. After seven steps rise together for 1.75 seconds. |
| Telepathy | [Mirror Walk](http://localhost:8765/?demo&game=match&v=2#co-op) | Both levels must stay within ten points of the drifting lantern and each other. Listen for three pitches converging. |
| Resonance Hoop | [Thermal Glider](http://localhost:8765/?demo&game=hoop&v=2#co-op) | Rise together or ease off to descend. Match pitches to stay inside the moving gate for 14 cumulative seconds. Similar levels widen the gate. |

Slow Canon and Thermal Glider engage shared lift above 52 and release it
below 48. Their match holds until the gap exceeds 11. This limits flicker.
To check isolation, switch versions mid-round, reset one and return to the
other. Its progress should remain. Exit demo to resume live input.

### Automatic reconnection (1.8.1)

Keep the Bluetooth streamers running. The hub checks for streams automatically.
A timed-out stream now drops independently. Solo keeps other battery readings in **Headsets**.
For OpenMuse devices that only report charge at startup, a launcher can call
`muse_charge.stream(command, address)` with an unbuffered OpenMuse command.
The hub uses that local reading until newer telemetry arrives. It marks readings
older than 75 seconds as Last. Run `python -m unittest test_battery` to check recovery.

### Headset details (1.8.2)

Open Headsets to edit the name, color and connector for each stream, even after
it disconnects. Choose Save headset details and reload to verify the labels.
The browser stores them under the full stream name for this site and profile.
Use the same hub address and port to see them again.

### Local recovery controls (1.9)

Run `python local_control.py --ble-python /path/to/bluetooth/venv/bin/python`
instead of hub.py. Use the usual hub environment for the launcher and a Python
with Bleak and Bluetooth permission for scans. No extra environment variables
are required. Keep the Muse streamers running separately. Open
http://localhost:8876/play#galaxy and choose Headsets. Rescan Bluetooth lists advertising
Muse devices. The streamers retry known headsets independently. Restart hub
replaces only the launcher's hub child. The controls use loopback port 9347
and accept requests from the local Mind Gym page on port 8876 only.

To test recovery, pause the hub child during an idle session. Expect a warning
after three seconds and a restart button after ten. Restart from the warning.
The current tab retains game state. The launcher keeps completed calibration
and battery timestamps in a temporary directory until the launcher exits.
An unfinished calibration must start over. Run `python -m unittest test_battery`
for the stream loss and session recovery tests.

### Headset labels (1.10)

Click **Edit** beside a headset's battery to change its name, color or
connector. **Headsets** also lists devices saved in this browser when
they disconnect. Select **Save headset details** and reload to verify.
Settings apply to the current browser profile and site address. Mind Gym
keys them by the full stream name. The four-character suffix is a display
shortcut and can repeat. Check the full identifier in the editor.


### Calibrating for visual or audio play (1.12)

Check the active headsets in Players. Use Together for a pair and wait for
both streams. Choose **Calibrate → Eyes open** for visual play or **Eyes
closed** for audio meditation. The five-second settling period does not
count toward the measurement. Rest your gaze on the stationary star or
close your eyes. The instructions fade as recording begins.

Each selected headset needs 30 seconds of usable EEG. The hub counts fresh
stream timestamps, skips invalid windows and uses the median marker score.
Contact checks cannot catch every movement. Recalibrate if you move the band.
A dropout pauses only that headset. Completed players keep their baselines
if you end early or the extra 90 seconds expire. Two falling notes in
eyes-closed mode mean check the screen. A rising bell signals completion,
including when game sound is off. Check speaker volume before starting.

The tab remembers the eye condition. Use **Recalibrate → Use saved** to
switch when the other baseline exists for every active player. Clear calibration
affects the chosen condition for active headsets. The local launcher keeps both
sets through child restarts. A standalone hub stores them in memory.
Existing baselines count as eyes open. Run `python -m unittest` to check
independent progress, rejected data, timeouts and recovery.

## Solo Practice (1.14)

With the hub running, open [Practice](http://localhost:8876/#practice) or
[Demo](http://localhost:8876/?demo#practice). Pick Me, a new nickname or Guest.
Use Players to select a headset. Calibrate in Practice for each new wearer and
eye condition. The hub keeps one baseline per headset and condition, so use
one controlling tab and recalibrate after someone else uses the headset.

Pick a marker and target, then start a session. The resting reference is 50.
Clean time counts fresh intervals up to 550 ms. Both endpoints must be in
range to earn time. Pauses, signal loss and excursions end a hold. The tree
grows over two cumulative hours. Big Dipper uses the same time and awards a
star every 30 accumulated seconds. Skipped days cost nothing. These visuals
represent practice time and do not measure changes in brain structure.

Profiles share browser-local storage on this origin. Anyone with access to
that browser can see summaries. Clearing site data erases progress. Guest
and Demo skip session logging. Guest calibration still updates the shared
headset baseline. Run `python3 smoke_practice.py` with Playwright and Chromium
for offline scoring and profile tests. It uses synthetic data.

### Sensor fit (1.15)

Open [Sensor fit](http://localhost:8876/?fit=live#galaxy) from Headsets or
click the four small bars beside a player. The bars show left ear, left brow,
right brow and right ear in that order. The panel can also show standby
headsets. [See example](http://localhost:8876/?fit=demo#galaxy) uses labeled
sample diagrams without changing the live input.

The signal check estimates usability from the filtered EEG window and amplifier
limits. It cannot directly measure electrode impedance. The fit prompt waits
1.8 seconds when all four readings fail. Scoring still responds immediately.
Practice and History show the time-weighted mean share of usable sensors
during measured intervals, including poor readings. Pauses and missing data
are excluded. The monitored duration appears beside the percentage.

Run `python3 -m unittest`, `python3 smoke_players.py` and
`python3 smoke_practice.py` to test classification, live UI updates, stale
data, player selection and session summaries with synthetic signals.

### Homepage archive (1.17)

Open [Homepage versions](http://localhost:8876/homepages) to compare designs.
The main page still uses the original Galaxy introduction. V5 (1.18) preserves the interactive introduction made for the Ideaflow project page. Its local buttons open the games, while the website links to GitHub. Preview controls
use simulated data and do not touch the hub's EEG streams. Game links open
the current app.

Keep existing numbered directories under `homepages/` intact. For a new
introduction add a fresh numbered directory with `hero.html` and a 1200×630
`preview.png`, register it in `homepages.DESIGNS` and run `python3 smoke_home.py`.
The previews share V1's frozen HTML and artwork. Archive a full copy of the
shell and its assets for future designs that change more than the introduction.

V6 (1.19) saves the purpose-led Ideaflow page. A version with a `content.html`
file replaces the whole page body inside the archive navigation. Use it for
designs without the shared session directory. Keep the preview free of site
analytics and live device data.

### HRV and Mind Gym coherence

Choose Heart Lab in Mind Gym. Try the labeled sample, import an emWave Pro
Live IBI text file (one interval per line, milliseconds or decimal seconds),
or select Connect Bluetooth on localhost in Chrome. Choose a heart monitor
with RR intervals. Disconnect ends this tab's connection.

RMSSD and SDRR use the displayed intervals (latest 360 live, all for files).
The experimental 0–100 score uses a rolling 64 seconds of RR data. Resample
at 4 Hz, remove a linear trend, apply a Hann window and measure power at
1/256 Hz spacing. Divide the power within four bins of the strongest peak
between 0.04 and 0.26 Hz by total power from 1/256 to 102/256 Hz.
This is a Mind Gym rhythm measure, independent of HeartMath's score.
Flat traces and large interval outliers suppress scoring. Contact warnings
pause metrics unless you select an unverified preview. Signal gaps reset
the window. The page stores no readings on the server.

Run `node test-heart.cjs` for offline checks. In the browser, try the sample
and import 800, 850, 800 on separate lines. Expect 50.0 ms RMSSD and a
coherence warm-up message. The live path requires sensor permission.
