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
import socket
import time
import webbrowser
from collections import deque
from pathlib import Path

import numpy as np
import pylsl
from aiohttp import WSMsgType, web
from scipy.signal import butter, hilbert, iirnotch, sosfiltfilt, tf2sos, welch

from layouts import LAYOUTS, layout_from_labels

FS = 256               # shared rate that synchrony is computed at
KEEP_SECONDS = 10      # history kept per headset
WIN_SECONDS = 2        # window for band power / complexity
SYNC_SECONDS = 4       # window for synchrony
SMOOTH = 0.05          # per-update easing of the markers
BANDS = {"delta": (1, 4), "theta": (4, 8), "alpha": (8, 13), "beta": (13, 30), "gamma": (30, 45)}
# Raw marker value -> 0..1 level for the games. Fixed ranges for now;
# a per-person calibration step should replace these.
RANGES = {"delta": (0.1, 0.6), "theta": (0.1, 0.5), "alpha": (0.1, 0.8), "beta": (0.03, 0.3),
          "gamma": (0.0, 0.1), "lzc": (0.9, 1.3)}
PLV_RANGE = (0.3, 0.95)
ALPHA_SOS = butter(4, [8, 13], "bandpass", fs=FS, output="sos")
HERE = Path(__file__).parent

RAIL = 350000.0        # microvolts; beyond this the amplifier is saturated (electrode off)
EEG_BAND = (1.0, 45.0) # everything is band-limited to this first: removes electrode drift and mains hum
MIN_SD, MAX_SD = 0.5, 75.0  # microvolts in that band; outside this a channel is flat or too noisy
AUTO_SECONDS = 90      # automatic calibration: each headset is scored against its own last 90 s
AUTO_MIN_SECONDS = 8   # ...once it has this much clean signal; before that, fixed ranges
CONN_SECONDS = 3       # window for electrode-to-electrode synchrony
CONN_DEFAULT = ("alpha", "alpha", "plv")  # band for bonds, band for electrode strength, measure
PAD_SECONDS = 2        # extra history filtered along with each window, so filter edges fall outside it

def clean_filter(fs):
    """The filter every channel passes through first: keep 1-45 Hz, and cut mains hum
    (50 and 60 Hz) sharply, since a loose electrode picks up a lot of it."""
    parts = [butter(4, EEG_BAND, "bandpass", fs=fs, output="sos")]
    for mains in (50.0, 60.0):
        if mains < fs / 2 - 1:
            parts.append(tf2sos(*iirnotch(mains, 12.0, fs=fs)))
    return np.vstack(parts)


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
        self.inlet = pylsl.StreamInlet(info, max_buflen=10, processing_flags=pylsl.proc_ALL)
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
        self.was_ok = np.zeros(len(self.keep), bool)
        self.held = 0      # updates in a row answered from the last good value
        self.hist = deque(maxlen=AUTO_SECONDS * 10)  # recent markers, ten per second
        self.auto = None   # rolling baseline from self.hist
        self.gap = 0       # updates in a row without a clean signal
        self.good = 0  # how many of the chosen channels currently carry a usable signal
        self.last_seen = time.time()
        self.smooth = None
        self.check_smooth = None
        self.band_sos = {}
        self.cal = None  # after calibration: {marker: (baseline mean, baseline sd)}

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
        railed = np.abs(w).max(axis=0) >= RAIL
        w = sosfiltfilt(self.sos, w - w.mean(axis=0), axis=0)[-n:]
        sd = w.std(axis=0)
        # A channel already in use is given more room before it is dropped, so one
        # sitting right at the limit does not flicker in and out.
        limit = np.where(self.was_ok, MAX_SD * 1.6, MAX_SD)
        ok = ~railed & (sd > MIN_SD) & (sd < limit)
        self.was_ok = ok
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

    def track(self, raw):
        """Automatic calibration: remember the recent markers and keep a rolling
        baseline from them. When the signal goes away for a few seconds (headset
        taken off, or handed to someone else) the memory is wiped, so the next
        wearer starts from their own baseline."""
        if raw is None:
            self.gap += 1
            if self.gap > 150:  # about 15 s without a clean signal
                self.hist.clear()
                self.auto = None
            return
        self.gap = 0
        if self.held:  # a held value is a repeat, not a new measurement
            return
        self.hist.append(raw)
        if len(self.hist) >= AUTO_MIN_SECONDS * 10 and len(self.hist) % 10 == 0:
            self.auto = {}
            for k, (lo, hi) in RANGES.items():
                vals = np.array([r[k] for r in self.hist])
                self.auto[k] = (float(vals.mean()), max(float(vals.std()), (hi - lo) / 10))

    def levels(self, raw, auto=False):
        """Raw marker values -> 0..1. Calibrated: the person's own baseline sits at
        0.5 and +/-2.5 standard deviations span the full range. Otherwise fixed ranges.
        With auto, the baseline is the rolling one from track()."""
        if not raw:
            return {k: 0.5 for k in RANGES}
        cal = self.auto if auto else self.cal
        if auto and not cal:  # still learning this wearer's baseline: stay neutral
            return {k: 0.5 for k in RANGES}
        out = {}
        for k, (lo, hi) in RANGES.items():
            if cal and k in cal:
                m, sd = cal[k]
                lo, hi = m - 2.5 * sd, m + 2.5 * sd
            out[k] = level(raw[k], lo, hi)
        return out

    def pull(self):
        chunk, ts = self.inlet.pull_chunk(timeout=0.0, max_samples=self.n(4))
        if ts:
            keep = self.n(KEEP_SECONDS)
            self.buf = np.concatenate([self.buf, np.asarray(chunk)[:, self.keep]])[-keep:]
            self.ts = np.concatenate([self.ts, ts])[-keep:]
            self.last_seen = time.time()

    def markers(self):
        x = self.signal(WIN_SECONDS)
        if x is None:
            # A short dropout: keep showing the last values for up to 3 s.
            if self.smooth is not None and self.held < 30:
                self.held += 1
                return dict(self.smooth)
            self.smooth = None
            return None
        self.held = 0
        f, p = welch(x, self.fs, nperseg=self.n(1))
        total = p[(f >= 1) & (f <= 45)].sum() or 1.0
        raw = {name: float(p[(f >= lo) & (f < hi)].sum() / total) for name, (lo, hi) in BANDS.items()}
        xc = x[::max(1, round(self.fs / FS))]  # complexity at a comparable rate for every device
        raw["lzc"] = lz_complexity("".join("1" if v else "0" for v in xc > np.median(xc)))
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


def synchrony(headsets):
    """Alpha-band phase locking (PLV) and envelope correlation for every pair,
    computed on a shared time grid built from the LSL timestamps."""
    sig = {h.key: h.signal(SYNC_SECONDS + 1) for h in headsets}
    ready = [h for h in headsets if sig[h.key] is not None]
    if len(ready) < 2:
        return []
    t_end = min(h.ts[-1] for h in ready)
    grid = t_end - SYNC_SECONDS + np.arange(SYNC_SECONDS * FS) / FS
    trim = FS // 2
    analytic = {}
    for h in ready:
        x = sig[h.key]
        xi = np.interp(grid, h.ts[-len(x):], x)
        analytic[h.key] = hilbert(sosfiltfilt(ALPHA_SOS, xi))[trim:-trim]
    pairs = []
    for i, a in enumerate(ready):
        for b in ready[i + 1:]:
            za, zb = analytic[a.key], analytic[b.key]
            plv = float(np.abs(np.mean(np.exp(1j * (np.angle(za) - np.angle(zb))))))
            aec = float(np.corrcoef(np.abs(za), np.abs(zb))[0, 1])
            pairs.append({"a": a.name, "b": b.name, "plv": plv, "aec": aec})
    return pairs


class Hub:
    def __init__(self, sim=None):
        self.sim = sim
        self.headsets = {}
        self.clients = set()
        self.calib = None      # running calibration: {"end", "seconds", "samples", "plv"}
        self.plv_base = None   # resting synchrony measured during calibration
        self.conn_opts = {}    # per browser page: which band and measure it wants
        self.conn = {}         # latest electrode-to-electrode synchrony per distinct choice
        self.ticks = 0
        self.fake = None       # fake 32-channel headset, started by --sim-enobio or a page's Simulate control
        self.fake_owned = False
        self.raw_pages = {}    # pages showing the Raw signal screen: page -> (headset name or None, filtered)
        self.sim_pages = set() # open pages that have Simulate switched on
        self.auto_cal = True   # score each headset against its own rolling baseline, no button needed
        self.stale = {}        # streams that are advertised but did not answer: key -> (name, retry time)
        self.look_now = None   # set to make discovery look for new streams straight away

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

    def start_calibration(self, seconds):
        seconds = min(max(float(seconds), 5.0), 300.0)
        self.calib = {"end": time.time() + seconds, "seconds": seconds, "samples": {}, "plv": []}

    def finish_calibration(self):
        c, self.calib = self.calib, None
        for key, rows in c["samples"].items():
            h = self.headsets.get(key)
            if h is None or len(rows) < 20:
                continue
            h.cal = {}
            for k, (lo, hi) in RANGES.items():
                vals = np.array([r[k] for r in rows])
                # floor the spread so a very still baseline doesn't make the games twitchy
                h.cal[k] = (float(vals.mean()), max(float(vals.std()), (hi - lo) / 10))
            print(f"calibrated {h.name}")
        if c["plv"]:
            self.plv_base = min(float(np.mean(c["plv"])), 0.8)

    def reset_calibration(self):
        self.calib = None
        self.plv_base = None
        for h in self.headsets.values():
            h.cal = None

    async def discover(self):
        loop = asyncio.get_running_loop()
        self.look_now = asyncio.Event()
        while True:
            try:
                infos = await loop.run_in_executor(None, lambda: pylsl.resolve_streams(1.0))
                now = time.time()
                self.stale = {k: v for k, v in self.stale.items() if v[1] > now}
                for info in infos:
                    key = info.source_id() or info.uid()
                    if info.type() != "EEG" or key in self.headsets or key in self.stale:
                        continue
                    # Opening happens off the main loop with a time limit: a stream can stay
                    # advertised after its sender has stopped answering, and would hang us.
                    headset = await loop.run_in_executor(None, open_headset, info)
                    if headset:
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

    def snapshot(self):
        now = time.time()
        for key, h in list(self.headsets.items()):
            h.pull()
            if now - h.last_seen > 5:
                print(f"- headset lost: {h.name}")
                h.close()
                del self.headsets[key]
        ordered = sorted(self.headsets.values(), key=lambda h: h.name)
        players = []
        for h in ordered:
            raw = h.markers()
            if raw and self.calib:
                self.calib["samples"].setdefault(h.key, []).append(raw)
            h.track(raw)
            players.append({
                "name": h.name,
                "ready": raw is not None,
                "calibrated": (h.auto if self.auto_cal else h.cal) is not None,
                "good": h.good, "channels": len(h.cols), "fs": h.fs, "fallback": h.fallback,
                "check": h.check(),
                "raw": raw or {},
                "levels": h.levels(raw, self.auto_cal),
            })
        pairs = synchrony(ordered)
        if self.calib:
            self.calib["plv"] += [p["plv"] for p in pairs]
        plv_lo = PLV_RANGE[0] if self.plv_base is None else self.plv_base
        sync_level = float(np.mean([level(p["plv"], plv_lo, PLV_RANGE[1]) for p in pairs])) if pairs else 0.0
        cal_state = {"active": False, "remaining": 0.0, "seconds": 0.0}
        if self.calib:
            cal_state = {"active": True, "remaining": max(self.calib["end"] - now, 0.0), "seconds": self.calib["seconds"]}
            if now >= self.calib["end"]:
                self.finish_calibration()
        self.ticks += 1
        if self.ticks % 5 == 0:  # twice a second, once per distinct choice among the open pages
            mapped = [h for h in ordered if h.layout]
            self.conn = {}
            for opts in set(self.conn_opts.values()) or {CONN_DEFAULT}:
                c = mapped[0].connectivity(*opts) if mapped else None
                if c:
                    c["headset"] = mapped[0].name
                self.conn[opts] = c
        out = {"players": players, "pairs": pairs, "sync_level": sync_level, "sim": None, "calibration": cal_state,
               "stale": sorted(name for name, _ in self.stale.values()), "auto_cal": self.auto_cal}
        if self.sim:
            out["sim"] = {"alpha": [float(a) for a in self.sim.alpha], "coupling": float(self.sim.coupling),
                          "auto": self.sim.auto}
        return out

    async def tick(self):
        while True:
            try:
                base = self.snapshot()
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
                        await ws.send_str(cache[(opts, want)])
                    except Exception:
                        self.clients.discard(ws)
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
                    self.start_calibration(d.get("seconds", 30))
                elif d.get("type") == "conn":
                    cur = dict(zip(("band", "power_band", "measure"), self.conn_opts.get(ws, CONN_DEFAULT)))
                    for key, allowed in (("band", BANDS), ("power_band", BANDS), ("measure", ("plv", "lag"))):
                        if d.get(key) in allowed:
                            cur[key] = d[key]
                    self.conn_opts[ws] = (cur["band"], cur["power_band"], cur["measure"])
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
                              "headset": first[0].name if first else None, "result": d.get("result")}
                    path.write_text(json.dumps(record, indent=2))
                    print(f"saved {path.name}")
                elif d.get("type") == "auto_cal":
                    self.auto_cal = bool(d.get("on"))
                elif d.get("type") == "calibrate_reset":
                    self.reset_calibration()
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
    app.add_routes([web.get("/", hub.index), web.get("/ws", hub.ws_handler)])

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
