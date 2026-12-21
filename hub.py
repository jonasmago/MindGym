"""Mind Gym hub.

Finds every EEG stream on the network (LSL), keeps them on one shared clock,
computes live markers per headset and synchrony between headsets, and serves
the visuals page plus a live data feed to any browser.

    python hub.py --sim 2        # two fake Muses, no hardware needed
    python hub.py                # real headsets streaming over LSL
"""
import argparse
import asyncio
import json
import math
import os
import socket
import time
import webbrowser
from collections import deque
from html import escape
from pathlib import Path

import numpy as np
import pylsl
from muse_charge import CACHE, initial_charge
from aiohttp import WSMsgType, web
from scipy.signal import butter, hilbert, iirnotch, sosfiltfilt, tf2sos, welch

import homepages
from layouts import LAYOUTS, layout_from_labels

FS = 256               # shared rate that synchrony is computed at
KEEP_SECONDS = 66      # history kept per headset
WIN_SECONDS = 2        # window for band power / complexity
PHASE_SECONDS = (60, 30)  # phase locking between headsets: preferred window, and the shortest accepted
PHASE_Z = 3.0          # phase locking counts as above chance from this many standard deviations
COMOVE_STEP = 2.0      # seconds between the samples used for "rising and falling together"
COMOVE_SAMPLES = (90, 45)  # how many of those are kept (3 min), and the fewest needed (90 s)
SMOOTH = 0.05          # per-update easing of the markers
BANDS = {"delta": (1, 4), "theta": (4, 8), "alpha": (8, 13), "beta": (13, 30), "gamma": (30, 45)}
# Raw marker value -> 0..1 level for the games, until the person has calibrated.
RANGES = {"delta": (0.1, 0.6), "theta": (0.1, 0.5), "alpha": (0.1, 0.8), "beta": (0.03, 0.3),
          "gamma": (0.0, 0.1), "lzc": (0.9, 1.3)}
# After calibration a level is the change from rest on a log scale, the same for everyone:
# resting = 0.5, and doubling a rhythm's amplitude (four times the power) = 1.
CAL_SPAN = math.log(4)
HERE = Path(__file__).parent

RAIL = 350000.0        # microvolts; beyond this the amplifier is saturated (electrode off)
EEG_BAND = (1.0, 45.0) # everything is band-limited to this first: removes electrode drift and mains hum
MIN_SD, MAX_SD = 0.5, 75.0  # microvolts in that band; outside this a channel is flat or too noisy
CONN_SECONDS = 3       # window for electrode-to-electrode synchrony
CONN_DEFAULT = ("alpha", "alpha", "plv", "")  # bond band, power band, measure, selected stream
PAD_SECONDS = 2        # extra history filtered along with each window, so filter edges fall outside it

def clean_filter(fs):
    """The filter every channel passes through first: keep 1-45 Hz, and cut mains hum
    (50 and 60 Hz) sharply, since a loose electrode picks up a lot of it."""
    parts = [butter(4, EEG_BAND, "bandpass", fs=fs, output="sos")]
    for mains in (50.0, 60.0):
        if mains < fs / 2 - 1:
            parts.append(tf2sos(*iirnotch(mains, 12.0, fs=fs)))
    return np.vstack(parts)


def clipped(w):
    """Channels stuck at the end of the amplifier's range, over and over: no skin contact."""
    return ((w == w.max(axis=0)) | (w == w.min(axis=0))).mean(axis=0) > 0.05


def level(value, lo, hi):
    return float(min(max((value - lo) / (hi - lo), 0.0), 1.0))


def lz_complexity(bits):
    """Dictionary-based Lempel-Ziv complexity, normalised so white noise is near 1."""
    seen, word = set(), ""
    for b in bits:
        word += b
        if word not in seen:
            seen.add(word)
            word = ""
    n = len(bits)
    return len(seen) * math.log2(n) / n


class Headset:
    def __init__(self, info):
        self.name = info.name()
        self.key = info.source_id() or info.uid()
        # Muse bridges already smooth their timestamps and leave a gap where Bluetooth lost
        # data. LSL's own dejittering assumes there are no gaps and would shift the timing.
        flags = pylsl.proc_ALL
        if "muse" in self.name.lower():
            flags = pylsl.proc_clocksync | pylsl.proc_monotonize
        self.inlet = pylsl.StreamInlet(info, max_buflen=10, recover=False, processing_flags=flags)
        nch = info.channel_count()
        self.fs = info.nominal_srate() or float(FS)
        self.sos = clean_filter(self.fs)
        # Prefer the channel names the stream publishes about itself; fall back to a
        # known layout for that channel count. self.keep = stream channels we store.
        named = layout_from_labels(self.stream_labels(nch))
        if named:
            self.keep, self.layout = named
        else:
            self.keep, self.layout = list(range(nch)), LAYOUTS.get(nch)  # None: no electrode map
        self.cols = self.layout.marker_cols if self.layout else list(range(len(self.keep)))
        self.buf = np.zeros((0, len(self.keep)))  # kept channels; the markers use only self.cols
        self.ts = np.zeros(0)
        self.fallback = False
        self.sensor_issues = {}
        self.ok = None  # per kept channel: does it currently carry a usable signal
        self.good = 0  # how many of the chosen channels currently carry a usable signal
        self.last_seen = time.time()
        self.smooth = None
        self.check_smooth = None
        self.band_sos = {}
        self.score_now = None     # latest marker scores (see scores()), not smoothed
        self.score_smooth = None  # the same, smoothed
        self.history = deque(maxlen=COMOVE_SAMPLES[0])  # score_now every COMOVE_STEP seconds
        self.cal = None  # after calibration: {marker: (resting score, span from rest to the top)}

    def stream_labels(self, nch):
        try:
            ch = self.inlet.info(timeout=3.0).desc().child("channels").child("channel")
            labels = []
            while not ch.empty() and len(labels) < nch:
                labels.append(ch.child_value("label"))
                ch = ch.next_sibling()
            return labels if len(labels) == nch else []
        except Exception:
            return []

    def n(self, seconds):
        return int(round(seconds * self.fs))

    def signal(self, seconds):
        """The last `seconds` as one clean trace: each chosen channel is band-limited
        to the EEG range, channels that are saturated, flat or too noisy are dropped,
        and the rest are averaged. Returns None when there is too little data or no
        usable channel."""
        n = self.n(seconds)
        if len(self.buf) < n + self.n(PAD_SECONDS):
            return None
        w = self.buf[-(n + self.n(PAD_SECONDS)):]
        railed = (np.abs(w).max(axis=0) >= RAIL) | clipped(w)
        w = sosfiltfilt(self.sos, w - w.mean(axis=0), axis=0)[-n:]
        sd = w.std(axis=0)
        ok = ~railed & (sd > MIN_SD) & (sd < MAX_SD)
        self.ok = ok
        self.sensor_issues = {}
        if self.layout:
            for i, name in enumerate(self.layout.names):
                if not ok[i]:
                    self.sensor_issues[name] = ("flat" if sd[i] <= MIN_SD else
                                                "clipped" if railed[i] else "noisy")
        pick = np.zeros(len(ok), bool)
        pick[self.cols] = True
        self.good = int((ok & pick).sum())
        self.fallback = self.good == 0 and bool(ok.any())  # preferred channels unusable: use the others
        use = ok if self.fallback else ok & pick
        if not use.any():
            return None
        return w[:, use].mean(axis=1)

    def check(self):
        """Fast, uncalibrated readings for the Signal check screen: alpha and muscle
        amplitude in microvolts over the last second, and a 3 s trace. Uses the median
        across every non-saturated chosen channel, with no noise rejection, so that a
        jaw clench shows up instead of being discarded."""
        n = self.n(3)
        if len(self.buf) < n + self.n(PAD_SECONDS):
            return None
        w = self.buf[-(n + self.n(PAD_SECONDS)):, self.cols]
        live = np.abs(w).max(axis=0) < RAIL
        if not live.any():
            return None
        w = sosfiltfilt(self.sos, w[:, live] - w[:, live].mean(axis=0), axis=0)[-n:]
        f, p = welch(w[-self.n(1):], self.fs, nperseg=self.n(1), axis=0)
        df = f[1] - f[0]
        amp = lambda lo, hi: float(np.median(np.sqrt(p[(f >= lo) & (f < hi)].sum(axis=0) * df)))
        now = {"alpha": amp(8, 13), "muscle": amp(25, 45)}
        prev = self.check_smooth or now
        self.check_smooth = {k: prev[k] + 0.35 * (now[k] - prev[k]) for k in now}
        step = max(1, round(self.fs / 100))
        return {**self.check_smooth, "trace": np.median(w, axis=1)[::step].round(1).tolist()}

    def connectivity(self, band, power_band, measure):
        """Synchrony between every pair of electrodes in `band`, plus each electrode's
        strength in `power_band`. Channels are re-referenced to the average of the
        usable ones first, which removes what the shared reference electrode adds to
        all of them. measure "plv" is plain phase locking; "lag" keeps only locking
        with a time lag, which ignores the instant smearing of one source across
        neighbouring electrodes."""
        n = self.n(CONN_SECONDS)
        pad = self.n(1)
        if not self.layout or len(self.buf) < n + 2 * pad:
            return None
        w = self.buf[-(n + 2 * pad):]
        railed = np.abs(w).max(axis=0) >= RAIL
        w = w - w.mean(axis=0)
        sd = sosfiltfilt(self.sos, w, axis=0)[pad:-pad].std(axis=0)
        ok = ~railed & (sd > MIN_SD) & (sd < MAX_SD)
        nch = w.shape[1]
        out = {"labels": self.layout.names, "pos": self.layout.positions, "good": ok.tolist(),
               "band": band, "power_band": power_band, "measure": measure,
               "matrix": [0.0] * (nch * (nch - 1) // 2), "power": [0.0] * nch}
        if ok.sum() < 2:
            return out
        w = w[:, ok] - w[:, ok].mean(axis=1, keepdims=True)

        def analytic(name):
            sos = self.band_sos.get(name)
            if sos is None:
                sos = self.band_sos[name] = butter(2, BANDS[name], "bandpass", fs=self.fs, output="sos")
            return hilbert(sosfiltfilt(sos, w, axis=0), axis=0)[pad:-pad]

        z = analytic(band)
        u = z / np.maximum(np.abs(z), 1e-12)
        c = (u.conj().T @ u) / len(u)
        if measure == "lag":
            c = np.abs(c.imag) / np.sqrt(np.maximum(1 - c.real ** 2, 1e-9))
        else:
            c = np.abs(c)
        full = np.zeros((nch, nch))
        idx = np.flatnonzero(ok)
        full[np.ix_(idx, idx)] = c
        out["matrix"] = full[np.triu_indices(nch, 1)].round(3).tolist()
        amp = np.abs(z if power_band == band else analytic(power_band)).mean(axis=0)
        rel = np.zeros(nch)
        rel[idx] = np.clip(amp / (2.5 * np.median(amp) + 1e-12), 0, 1)
        out["power"] = rel.round(3).tolist()
        return out

    def traces(self, filtered, seconds=5):
        """Every kept channel over the last few seconds, for the Raw signal screen.
        Thinned to about 128 points per second, which is plenty for a screen."""
        n, pad, edge = self.n(seconds), self.n(PAD_SECONDS), self.n(0.25)
        if len(self.buf) < n + pad + edge:
            return None
        w = self.buf[-(n + pad + edge):]
        railed = np.abs(w).max(axis=0) >= RAIL
        clean = sosfiltfilt(self.sos, w - w.mean(axis=0), axis=0)[-(n + edge):-edge]
        sd = clean.std(axis=0)
        show = clean if filtered else w[-n:] - np.median(w[-n:], axis=0)
        step = max(1, round(self.fs / 128))
        names = self.layout.names if self.layout else [f"ch {i + 1}" for i in range(w.shape[1])]
        return {"headset": self.name, "labels": names, "fs": self.fs, "seconds": seconds, "filtered": filtered,
                "data": [np.round(show[::step, i], 1).tolist() for i in range(w.shape[1])],
                "sd": np.round(sd, 1).tolist(), "railed": railed.tolist(),
                "good": (~railed & (sd > MIN_SD) & (sd < MAX_SD)).tolist()}

    def levels(self, raw, baseline):
        """Markers -> 0..1. Calibrated: change from the person's own rest (0.5).
        Otherwise the raw value in a fixed range."""
        if not raw:
            return {k: 0.5 for k in RANGES}  # "ready" is False then, and the games leave this headset out
        out = {}
        for k, (lo, hi) in RANGES.items():
            if baseline and k in baseline:
                rest, span = baseline[k]
                out[k] = level(self.score_smooth[k], rest - span, rest + span)
            else:
                out[k] = level(raw[k], lo, hi)
        return out

    def pull(self):
        chunk, ts = self.inlet.pull_chunk(timeout=0.0, max_samples=self.n(4))
        if ts:
            keep = self.n(KEEP_SECONDS)
            self.buf = np.concatenate([self.buf, np.asarray(chunk)[:, self.keep]])[-keep:]
            self.ts = np.concatenate([self.ts, ts])[-keep:]
            self.last_seen = time.time()

    @staticmethod
    def scores(f, p, raw):
        """Each band against the rest of the signal, as a log ratio. Unlike a share of the
        total, this has no ceiling, so the same relative rise counts the same for people
        with weak and strong rhythms. Alpha is compared with its neighbours only (4-7 and
        15-21 Hz, leaving a gap because strong alpha spills over): movement (slower) and
        muscle (faster) then disturb it less."""
        def power(lo, hi):
            return float(p[(f >= lo) & (f < hi)].sum())
        out = {}
        for name, (lo, hi) in BANDS.items():
            rest = power(4, 7) + power(15, 21) if name == "alpha" else power(1, 45) - power(lo, hi)
            out[name] = math.log((power(lo, hi) + 1e-9) / (rest + 1e-9))
        out["lzc"] = raw["lzc"]
        return out

    def markers(self):
        x = self.signal(WIN_SECONDS)
        if x is None:
            self.smooth = self.score_now = self.score_smooth = None
            return None
        f, p = welch(x, self.fs, nperseg=self.n(1))
        total = p[(f >= 1) & (f <= 45)].sum() or 1.0
        raw = {name: float(p[(f >= lo) & (f < hi)].sum() / total) for name, (lo, hi) in BANDS.items()}
        xc = x[::max(1, round(self.fs / FS))]  # complexity at a comparable rate for every device
        raw["lzc"] = lz_complexity("".join("1" if v else "0" for v in xc > np.median(xc)))
        self.score_now = self.scores(f, p, raw)
        if self.score_smooth is None:
            self.score_smooth = self.score_now
        else:
            self.score_smooth = {k: v + SMOOTH * (self.score_now[k] - v) for k, v in self.score_smooth.items()}
        # A 2 s estimate is jumpy; ease it (time constant about 2 s at 10 updates/s).
        if self.smooth is None:
            self.smooth = raw
        else:
            self.smooth = {k: self.smooth[k] + SMOOTH * (raw[k] - self.smooth[k]) for k in raw}
        return dict(self.smooth)

    def close(self):
        try:
            self.inlet.close_stream()
        except Exception:
            pass


def open_headset(info):
    """Connect to a stream, giving up after a few seconds. Returns None on failure."""
    try:
        headset = Headset(info)
        headset.inlet.open_stream(timeout=3.0)
        return headset
    except Exception:
        return None


def phase_locking(a, b, band):
    """Phase locking between two headsets in one band, corrected for chance.

    Any two people with a similar rhythm look locked for a while. So the real value is
    compared with the same two recordings slid against each other in time, where any lock
    can only be chance. z = how far the real value stands above those, in standard
    deviations. Returns None without a long enough clean stretch from both."""
    for seconds in PHASE_SECONDS:
        xa, xb = a.signal(seconds + 2), b.signal(seconds + 2)
        if xa is not None and xb is not None:
            break
    else:
        return None
    t_end = min(a.ts[-1], b.ts[-1])
    grid = t_end - seconds - 1 + np.arange((seconds + 1) * FS) / FS
    if grid[0] < max(a.ts[-len(xa)], b.ts[-len(xb)]):  # the two recordings do not overlap for long enough
        return None
    sos = butter(4, BANDS[band], "bandpass", fs=FS, output="sos")
    trim = FS // 2
    unit = []
    for h, x in ((a, xa), (b, xb)):
        z = hilbert(sosfiltfilt(sos, np.interp(grid, h.ts[-len(x):], x)))[trim:-trim]
        unit.append(z / np.maximum(np.abs(z), 1e-12))
    # phase locking at every possible time shift in one go
    shifted = np.abs(np.fft.ifft(np.fft.fft(unit[0]) * np.conj(np.fft.fft(unit[1])))) / len(unit[0])
    chance = shifted[2 * FS:-2 * FS]
    z = (shifted[0] - chance.mean()) / max(chance.std(), 1e-3)
    return {"plv": float(shifted[0]), "z": float(z), "above": bool(z > PHASE_Z), "seconds": seconds}


def moving_together(a, b):
    """Do two people's markers rise and fall together over the last minutes? For each
    marker: r = correlation, and whether it beats 95% of time-shifted versions of itself."""
    n = min(len(a.history), len(b.history))
    rows = [(x, y) for x, y in zip(list(a.history)[-n:], list(b.history)[-n:]) if x and y] if n else []
    out = {"seconds": len(rows) * COMOVE_STEP, "needed": COMOVE_SAMPLES[1] * COMOVE_STEP, "markers": {}}
    if len(rows) < COMOVE_SAMPLES[1]:
        return out
    for k in RANGES:
        x, y = (np.array([row[i][k] for row in rows]) for i in (0, 1))
        x, y = x - x.mean(), y - y.mean()
        norm = math.sqrt((x @ x) * (y @ y)) + 1e-12
        r = float(x @ y / norm)
        chance = [float(x @ np.roll(y, s) / norm) for s in range(5, len(x) - 4)]
        out["markers"][k] = {"r": r, "above": bool(np.mean([c >= r for c in chance]) < 0.05)}
    return out


class Hub:
    def __init__(self, sim=None):
        self.sim = sim
        self.headsets = {}
        self.power_inlets = {}
        self.power = {}  # EEG stream name -> (last valid percent, receipt time)
        self.clients = set()
        self.calib = None
        self.cal_result = {}
        self.closed_cal = {}
        self.pairs = []        # latest synchrony for every pair of headsets
        self.saved_cal = {}    # calibration of headsets that dropped out, for when they return
        self.next_sample = 0.0 # when to take the next sample for "rising and falling together"
        self.conn_opts = {}    # per browser page: which band and measure it wants
        self.conn = {}         # latest electrode-to-electrode synchrony per distinct choice
        self.ticks = 0
        self.fake = None       # fake 32-channel headset, started by --sim-enobio or a page's Simulate control
        self.fake_owned = False
        self.raw_pages = {}    # pages showing the Raw signal screen: page -> (headset name or None, filtered)
        self.sim_pages = set() # open pages that have Simulate switched on
        self.stale = {}        # streams that are advertised but did not answer: key -> (name, retry time)
        self.look_now = None   # set to make discovery look for new streams straight away

        directory = os.environ.get("MINDGYM_SESSION")
        self.checkpoint = Path(directory) / "state.json" if directory else None
        self.last_state = None
        if self.checkpoint and self.checkpoint.exists():
            state = json.loads(self.checkpoint.read_text())
            self.saved_cal = state["cal"]
            self.closed_cal = state.get("closed", {})
            self.power = state["power"]
        if self.checkpoint:
            # Recover the launcher's recent readings even before a band reconnects.
            for path in CACHE.glob("*"):
                name = f"Muse-EEG ({path.name})"
                reading = initial_charge(name)
                if reading and reading[1] > self.power.get(name, (None, -float("inf")))[1]:
                    self.power[name] = reading

    def save_session(self):
        if not self.checkpoint:
            return
        cal = {**self.saved_cal, **{k: h.cal for k, h in self.headsets.items() if h.cal}}
        state = json.dumps({"cal": cal, "closed": self.closed_cal, "power": self.power}, sort_keys=True)
        if self.last_state != state:
            try:
                temp = self.checkpoint.with_suffix(".tmp")
                temp.write_text(state)
                temp.replace(self.checkpoint)
                self.last_state = state
            except OSError as exc:
                print("Could not save session:", exc)

    def sync_fake(self):
        if self.sim_pages and self.fake is None:
            from muse_sim import EnobioSim
            self.fake = EnobioSim().start()
            self.fake_owned = True
            if self.look_now:
                self.look_now.set()
        elif not self.sim_pages and self.fake is not None and self.fake_owned:
            self.fake.stop()
            self.fake = None

    def start_calibration(self, seconds, eyes="open", names=None):
        if self.calib or eyes not in ("open", "closed"):
            return
        tracks = {key: {"name": h.name, "clean": 0., "rows": [], "last": None}
                  for key, h in self.headsets.items() if names is None or h.name in names}
        if not tracks:
            return
        now = time.monotonic()
        self.calib = {"eyes": eyes, "seconds": min(max(float(seconds), 5.), 300.),
                      "start": now + 5, "tracks": tracks}
        self.cal_result = {}

    def calibration_state(self):
        c = self.calib
        if not c:
            return {"active": False, "remaining": 0, "seconds": 0, **self.cal_result}
        now = time.monotonic()
        duration = c["seconds"]
        settle = max(0., c["start"] - now)
        progress = []
        for key, track in c["tracks"].items():
            h = self.headsets.get(key)
            state = "settling"
            if track["clean"] >= duration:
                state = "ready"
            elif not h or time.time() - h.last_seen > .5:
                state = "offline"
                track["last"] = None
            elif not h.score_now or not all(math.isfinite(v) for v in h.score_now.values()):
                state = "fit"
                track["last"] = None
            elif not settle:
                # Count fresh EEG time only, never repeated reads of the same buffer.
                stamp = float(h.ts[-1])
                last = track["last"]
                track["last"] = stamp
                state = "recording"
                if last is not None and 0 < stamp-last <= .5:
                    track["rows"].append(h.score_now)
                    track["clean"] = min(duration, track["clean"] + stamp-last)
                if track["clean"] >= duration:
                    baseline = {}
                    for k, (lo, hi) in RANGES.items():
                        vals = np.array([row[k] for row in track["rows"]])
                        rest = float(np.median(vals))
                        mad = float(np.median(np.abs(vals-rest)))
                        span = CAL_SPAN if k in BANDS else max(2.5 * 1.4826 * mad, (hi-lo)/4)
                        baseline[k] = (rest, span)
                    if c["eyes"] == "closed":
                        self.closed_cal[key] = baseline
                    else:
                        h.cal = baseline
                    state = "ready"
            progress.append({"name": track["name"], "clean": track["clean"], "state": state})
        remaining = duration - min(p["clean"] for p in progress)
        if remaining <= 0 or now > c["start"] + duration + 90:
            self.cal_result = {"result": "done" if remaining <= 0 else "timeout", "eyes": c["eyes"],
                               "completed": [p["name"] for p in progress if p["state"] == "ready"]}
            self.calib = None
            return self.calibration_state()
        return {"active": True, "seconds": duration, "remaining": remaining,
                "settle": settle, "eyes": c["eyes"], "tracks": progress}

    def reset_calibration(self, eyes="open", names=None):
        if self.calib:
            return
        for key, h in self.headsets.items():
            if names is not None and h.name not in names:
                continue
            if eyes == "closed":
                self.closed_cal.pop(key, None)
            else:
                h.cal = None
                self.saved_cal.pop(key, None)

    async def discover(self):
        loop = asyncio.get_running_loop()
        self.look_now = asyncio.Event()
        while True:
            try:
                infos = await loop.run_in_executor(None, lambda: pylsl.resolve_streams(1.0))
                now = time.time()
                self.discover_power(infos)
                self.stale = {k: v for k, v in self.stale.items() if v[1] > now}
                for info in infos:
                    key = info.source_id() or info.uid()
                    if info.type() != "EEG" or key in self.headsets or key in self.stale:
                        continue
                    # Opening happens off the main loop with a time limit: a stream can stay
                    # advertised after its sender has stopped answering, and would hang us.
                    headset = await loop.run_in_executor(None, open_headset, info)
                    if headset:
                        headset.cal = self.saved_cal.pop(key, None)
                        self.headsets[key] = headset
                        print(f"+ headset connected: {info.name()}", flush=True)
                    else:
                        self.stale[key] = (info.name(), now + 20)  # try again in 20 s
                        print(f"! {info.name()} is advertised but not answering", flush=True)
            except Exception as e:  # keep looking even if one lookup fails
                print("discovery error:", e)
            self.look_now.clear()
            try:
                await asyncio.wait_for(self.look_now.wait(), 3)
            except asyncio.TimeoutError:
                pass

    def discover_power(self, infos):
        # OpenMuse names the EEG and battery outlets with the same device ID.
        for info in infos:
            if info.type() == "EEG":
                reading = initial_charge(info.name())
                if reading and reading[1] > self.power.get(info.name(), (None, -float("inf")))[1]:
                    self.power[info.name()] = reading
            if info.type() != "Battery" or info.channel_count() != 1:
                continue
            name = info.name()
            if not name.startswith("Muse-BATTERY (") or not name.endswith(")"):
                continue
            eeg = name.replace("Muse-BATTERY (", "Muse-EEG (", 1)
            current = self.power_inlets.get(eeg)
            if current and current[0] == info.uid():
                continue
            try:
                inlet = pylsl.StreamInlet(info, max_buflen=30, recover=False)
                self.power_inlets[eeg] = (info.uid(), inlet, time.monotonic())
            except Exception as exc:
                print("Battery stream unavailable:", exc)

    def battery_snapshot(self):
        now = time.monotonic()
        for name, (uid, inlet, opened) in list(self.power_inlets.items()):
            try:
                samples, _ = inlet.pull_chunk(timeout=0, max_samples=16)
                for sample in samples:
                    if sample and 0 <= sample[0] <= 100:
                        self.power[name] = (round(sample[0]), now)
                        self.power_inlets[name] = (uid, inlet, now)
                if not samples and now - opened > 150:
                    del self.power_inlets[name]
            except Exception as exc:
                print("Battery stream interrupted:", exc)
                del self.power_inlets[name]
        # Allow for Athena firmware that sends battery packets roughly 32 seconds apart.
        return {name: {"percent": value, "fresh": now - stamp < 75}
                for name, (value, stamp) in self.power.items()}

    def synchrony(self, ordered):
        bands = {opts[0] for opts in self.conn_opts.values()} or {CONN_DEFAULT[0]}
        return [{"a": a.name, "b": b.name, "together": moving_together(a, b),
                 "phase": {band: phase_locking(a, b, band) for band in bands}}
                for i, a in enumerate(ordered) for b in ordered[i + 1:]]

    def snapshot(self):
        now = time.time()
        for key, h in list(self.headsets.items()):
            try:
                h.pull()
                expired = now - h.last_seen > 5
            except (pylsl.util.TimeoutError, pylsl.util.LostError) as exc:
                # Drop this inlet and let discovery reopen it. Keep serving other players.
                print(f"Stream interrupted: {h.name}: {exc}")
                expired = True
            if expired:
                print(f"- headset lost: {h.name}")
                if h.cal:
                    self.saved_cal[key] = h.cal
                h.close()
                del self.headsets[key]
                if self.look_now:
                    self.look_now.set()
        ordered = sorted(self.headsets.values(), key=lambda h: h.name)
        players = []
        readings = [(h, h.markers()) for h in ordered]
        cal_state = self.calibration_state()
        for h, raw in readings:
            closed = self.closed_cal.get(h.key)
            players.append({
                "name": h.name, "mapped": bool(h.layout),
                "sampleTime": h.last_seen, "fresh": now - h.last_seen <= .5,
                "ready": raw is not None,
                "calibrated": h.cal is not None,
                "good": h.good, "channels": len(h.cols), "fs": h.fs, "fallback": h.fallback,
                "sensorIssues": h.sensor_issues if h.layout and h.ok is not None else {},
                "sensors": dict(zip(h.layout.names, h.ok.tolist())) if h.layout and h.ok is not None else {},
                "check": h.check(),
                "raw": raw or {},
                "levels": h.levels(raw, h.cal),
                "closedLevels": h.levels(raw, closed), "closedCalibrated": bool(closed),
            })
        if now >= self.next_sample:
            self.next_sample = now + COMOVE_STEP
            for h in ordered:
                h.history.append(h.score_now)
            self.pairs = self.synchrony(ordered)
        self.ticks += 1
        if self.ticks % 5 == 0:  # twice a second, once per distinct choice among the open pages
            mapped = [h for h in ordered if h.layout]
            self.conn = {}
            for opts in set(self.conn_opts.values()) or {CONN_DEFAULT}:
                pick = next((h for h in mapped if not opts[3] or h.name == opts[3]), None)
                c = pick.connectivity(*opts[:3]) if pick else None
                if c:
                    c["headset"] = pick.name
                self.conn[opts] = c
        out = {"players": players, "batteries": self.battery_snapshot(), "pairs": self.pairs, "sim": None, "calibration": cal_state,
               "stale": sorted(name for name, _ in self.stale.values())}
        if self.sim:
            out["sim"] = {"alpha": [float(a) for a in self.sim.alpha], "coupling": float(self.sim.coupling),
                          "auto": self.sim.auto}
        return out

    async def tick(self):
        while True:
            try:
                base = self.snapshot()
                self.save_session()
                cache = {}
                for ws in list(self.clients):
                    opts = self.conn_opts.get(ws, CONN_DEFAULT)
                    want = self.raw_pages.get(ws)
                    if (opts, want) not in cache:
                        msg = {**base, "conn": self.conn.get(opts)}
                        if want:  # the traces are bulky, so only pages on that screen get them
                            ordered = sorted(self.headsets.values(), key=lambda h: h.name)
                            pick = next((h for h in ordered if h.name == want[0]), ordered[0] if ordered else None)
                            msg["rawview"] = pick.traces(want[1]) if pick else None
                        cache[(opts, want)] = json.dumps(msg)
                    try:
                        # A page that stops reading (a sleeping phone, say) must not hold up the
                        # rest. It reconnects by itself later.
                        await asyncio.wait_for(ws.send_str(cache[(opts, want)]), 1.0)
                    except Exception:
                        self.clients.discard(ws)
                        if ws._req and ws._req.transport:
                            ws._req.transport.abort()
            except Exception as e:
                print("processing error:", e)
            await asyncio.sleep(0.1)

    async def ws_handler(self, request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        self.clients.add(ws)
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                d = json.loads(msg.data)
                if d.get("type") == "calibrate":
                    self.start_calibration(d.get("seconds", 30), d.get("eyes", "open"), d.get("names"))
                elif d.get("type") == "calibrate_cancel":
                    self.calib = None
                    self.cal_result = {"result": "cancelled"}
                elif d.get("type") == "conn":
                    cur = dict(zip(("band", "power_band", "measure"), self.conn_opts.get(ws, CONN_DEFAULT)))
                    for key, allowed in (("band", BANDS), ("power_band", BANDS), ("measure", ("plv", "lag"))):
                        if d.get(key) in allowed:
                            cur[key] = d[key]
                    name = d.get("headset")
                    self.conn_opts[ws] = (cur["band"], cur["power_band"], cur["measure"],
                                          name if isinstance(name, str) else "")
                elif d.get("type") == "raw":
                    if d.get("on"):
                        self.raw_pages[ws] = (d.get("headset"), bool(d.get("filtered", True)))
                    else:
                        self.raw_pages.pop(ws, None)
                elif d.get("type") == "simulate":
                    # A page's Simulate control. The fake 32-channel headset runs for as
                    # long as at least one open page has Simulate switched on.
                    (self.sim_pages.add if d.get("on") else self.sim_pages.discard)(ws)
                    self.sync_fake()
                    if d.get("on") and self.fake is not None:
                        drive = d.get("drive")
                        self.fake.drive = (float(drive[0]), float(drive[1])) if drive else None
                elif d.get("type") == "save_test":
                    folder = HERE / "recordings"
                    folder.mkdir(exist_ok=True)
                    path = folder / time.strftime("test-%Y%m%d-%H%M%S.json")
                    first = sorted(self.headsets.values(), key=lambda h: h.name)[:1]
                    record = {"time": time.strftime("%Y-%m-%d %H:%M:%S"),
                              "headset": d.get("headset") or (first[0].name if first else None),
                              "result": d.get("result")}
                    path.write_text(json.dumps(record, indent=2))
                    print(f"saved {path.name}")
                elif d.get("type") == "calibrate_reset":
                    self.reset_calibration(d.get("eyes", "open"), d.get("names"))
                elif d.get("type") == "sim" and self.sim:
                    self.sim.auto = bool(d.get("auto", False))
                    if not self.sim.auto:
                        alpha = d.get("alpha") or []
                        self.sim.alpha = [float(alpha[i]) if i < len(alpha) else 0.5 for i in range(self.sim.n)]
                        self.sim.coupling = float(d.get("coupling", self.sim.coupling))
        finally:
            self.clients.discard(ws)
            self.conn_opts.pop(ws, None)
            self.sim_pages.discard(ws)
            self.raw_pages.pop(ws, None)
            self.sync_fake()
        return ws

    async def landing(self, request):
        roadmap = request.path == "/roadmap"
        title = "Roadmap — Mind Gym" if roadmap else "Mind Gym — Solo and co-op EEG games"
        description = ("See released features, proposed experiments and deferred research." if roadmap
                       else "Explore live EEG visuals, grow a practice tree or play together. Try a demo without a headset.")
        html = (HERE / "home.html").read_text(encoding="utf-8")
        for key, value in {"view": "roadmap" if roadmap else "home", "title": title,
                           "description": description, "image": str(request.url.with_path("/preview.png"))}.items():
            html = html.replace("{{" + key + "}}", escape(value))
        return web.Response(text=html, content_type="text/html", headers={"Cache-Control": "no-store"})

    async def asset(self, request):
        files = {"/heart": "heart.html", "/home.js": "home.js", "/preview.png": "docs/preview.png"}
        return web.FileResponse(HERE / files[request.path], headers={"Cache-Control": "no-cache"})

    async def index(self, request):
        return web.FileResponse(HERE / "index.html", headers={"Cache-Control": "no-store"})


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser(description="Mind Gym hub")
    ap.add_argument("--sim", type=int, default=0, metavar="N", help="also run N fake Muse headsets")
    ap.add_argument("--sim-enobio", action="store_true", help="also run a fake 32-channel Enobio")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true", help="open the visuals in the default browser")
    args = ap.parse_args()

    sim = None
    if args.sim:
        from muse_sim import MuseSim
        sim = MuseSim(args.sim).start()

    hub = Hub(sim)
    if args.sim_enobio:
        from muse_sim import EnobioSim
        hub.fake = EnobioSim().start()
    app = web.Application()
    app.add_routes(homepages.routes())
    app.add_routes([web.get("/", hub.landing), web.get("/roadmap", hub.landing),
                    web.get("/heart", hub.asset), web.get("/home.js", hub.asset), web.get("/preview.png", hub.asset),
                    web.get("/play", hub.index), web.get("/ws", hub.ws_handler)])

    async def start_tasks(app):
        app["tasks"] = [asyncio.create_task(hub.discover()), asyncio.create_task(hub.tick())]

    app.on_startup.append(start_tasks)
    print(f"Mind Gym running:  http://localhost:{args.port}")
    ip = lan_ip()
    if ip:
        print(f"Other devices on this WiFi:  http://{ip}:{args.port}")
    if args.open:
        webbrowser.open(f"http://localhost:{args.port}")
    web.run_app(app, host="0.0.0.0", port=args.port, print=None)


if __name__ == "__main__":
    main()
