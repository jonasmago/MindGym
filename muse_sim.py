"""muse_sim: fake Muse headsets.

Publishes LSL streams shaped like a real Muse (type EEG, 4 channels
TP9/AF7/AF8/TP10, 256 Hz, 12-sample packets) so the rest of the pipeline can
be built and tested without hardware.

Run standalone:   python muse_sim.py --players 2
Knobs (per player alpha strength, coupling between players) can be set from
code via the MuseSim object; the hub exposes them to the web page.
"""
import argparse
import math
import threading
import time

import numpy as np
from pylsl import StreamInfo, StreamOutlet
from scipy.signal import lfilter

FS = 256
CHANNELS = ["TP9", "AF7", "AF8", "TP10"]
CHUNK = 12  # a real Muse sends 12 samples per Bluetooth packet
ALPHA_WEIGHT = np.array([1.0, 0.5, 0.5, 1.0])  # alpha is stronger behind the ears


class _Filtered:
    """White noise through an all-pole filter, normalised to unit variance."""

    def __init__(self, a, rng):
        self.a, self.rng = a, rng
        self.zi = np.zeros(len(a) - 1)
        self.gain = 1.0
        self.gain = 1.0 / self.step(20000).std()

    def step(self, n):
        y, self.zi = lfilter([1.0], self.a, self.rng.standard_normal(n), zi=self.zi)
        return y * self.gain


def _resonator(freq, r, rng):
    w = 2 * math.pi * freq / FS
    return _Filtered([1.0, -2 * r * math.cos(w), r * r], rng)


class MuseSim:
    def __init__(self, players=2, seed=None):
        self.n = players
        self.alpha = [0.5] * players  # 0..1 alpha strength per player
        self.coupling = 0.5           # 0..1 share of alpha rhythm common to all players
        self.auto = True              # drift the knobs slowly on their own
        rng = np.random.default_rng(seed)
        self._rng = rng
        self._shared = _resonator(10, 0.97, rng)
        self._own = [_resonator(10, 0.97, rng) for _ in range(players)]
        self._beta = [_resonator(20, 0.95, rng) for _ in range(players)]
        self._bg = [[_Filtered([1.0, -0.95], rng) for _ in CHANNELS] for _ in range(players)]
        self._blink = [np.zeros(0) for _ in range(players)]
        self._stop = threading.Event()
        self.outlets = []
        for i in range(players):
            info = StreamInfo(f"Muse-SIM-{i + 1}", "EEG", len(CHANNELS), FS, "float32", f"muse-sim-{i + 1}")
            chans = info.desc().append_child("channels")
            for label in CHANNELS:
                ch = chans.append_child("channel")
                ch.append_child_value("label", label)
                ch.append_child_value("unit", "microvolts")
                ch.append_child_value("type", "EEG")
            self.outlets.append(StreamOutlet(info, CHUNK))

    def _generate(self, i, n, shared):
        c = min(max(self.coupling, 0.0), 1.0)
        a = min(max(self.alpha[i], 0.0), 1.0)
        alpha = math.sqrt(c) * shared + math.sqrt(1 - c) * self._own[i].step(n)
        beta = 4.0 * self._beta[i].step(n)
        out = np.empty((n, len(CHANNELS)))
        for k in range(len(CHANNELS)):
            out[:, k] = (ALPHA_WEIGHT[k] * (3 + 27 * a) * alpha + beta
                         + 10.0 * self._bg[i][k].step(n) + 2.0 * self._rng.standard_normal(n))
        # eye blinks: big slow bumps on the two frontal channels, every ~6 s
        if len(self._blink[i]) == 0 and self._rng.random() < n / FS / 6:
            self._blink[i] = 150.0 * np.sin(np.linspace(0, math.pi, int(0.3 * FS)))
        if len(self._blink[i]):
            b = self._blink[i][:n]
            out[:len(b), 1] += b
            out[:len(b), 2] += b
            self._blink[i] = self._blink[i][n:]
        return out

    def run(self):
        start = time.perf_counter()
        sent = 0
        while not self._stop.is_set():
            t = time.perf_counter() - start
            if self.auto:
                self.alpha = [0.5 + 0.45 * math.sin(t * 0.23 + 2 * i) * math.cos(t * 0.071 + i) for i in range(self.n)]
                self.coupling = 0.5 + 0.5 * math.sin(t * 0.11 + 4)
            due = int(t * FS)
            if due - sent > FS:  # fell far behind (e.g. laptop slept): skip ahead
                sent = due - CHUNK
            while due - sent >= CHUNK:
                shared = self._shared.step(CHUNK)
                for i, outlet in enumerate(self.outlets):
                    outlet.push_chunk(self._generate(i, CHUNK, shared).astype(np.float32).tolist())
                sent += CHUNK
            time.sleep(0.01)

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()
        return self

    def stop(self):
        self._stop.set()


class EnobioSim:
    """A fake Enobio 32: 32 channels at 500 Hz in NIC2's channel order. A few
    rhythm sources sit at different places on the head and wax and wane, so
    groups of electrodes synchronise and separate over time."""

    FS = 500
    CHUNK = 25

    def __init__(self, seed=None):
        from layouts import LAYOUTS, position
        lay = LAYOUTS[32]
        rng = np.random.default_rng(seed)
        self._rng = rng
        pos = np.array(lay.positions)
        # (centre electrode, frequency in Hz, spatial spread)
        spec = [("Oz", 10, 0.75), ("Fz", 6, 0.6), ("C3", 11, 0.45), ("C4", 20, 0.45), ("P4", 10, 0.5), ("F7", 9, 0.4)]
        self._src = []
        for name, freq, spread in spec:
            d = np.linalg.norm(pos - np.array(position(name)), axis=1)
            w = 2 * math.pi * freq / self.FS
            gen = _Filtered([1.0, -2 * 0.985 * math.cos(w), 0.985 ** 2], rng)
            self._src.append((np.exp(-(d / spread) ** 2), gen))
        self._bg = [_Filtered([1.0, -0.95], rng) for _ in lay.names]
        self.drive = None
        self._stop = threading.Event()
        info = StreamInfo("Enobio-SIM", "EEG", 32, self.FS, "float32", "enobio-sim")
        self.outlet = StreamOutlet(info, self.CHUNK)

    def run(self):
        start = time.perf_counter()
        sent = 0
        n = self.CHUNK
        while not self._stop.is_set():
            t = time.perf_counter() - start
            due = int(t * self.FS)
            if due - sent > self.FS:
                sent = due - n
            while due - sent >= n:
                out = np.stack([4.0 * g.step(n) for g in self._bg], axis=1) + self._rng.standard_normal((n, 32))
                for k, (weights, gen) in enumerate(self._src):
                    strength = 14.0 * (0.5 + 0.5 * math.sin(t * (0.13 + 0.05 * k) + 1.7 * k)) ** 2
                    if self.drive:  # steered from the page: first value drives the back-of-head alpha
                        # source, second the frontal theta source; the rest stay quiet
                        strength = 16.0 * self.drive[k] ** 2 if k < 2 else 1.5
                    out += strength * np.outer(gen.step(n), weights)
                self.outlet.push_chunk(out.astype(np.float32).tolist())
                sent += n
            time.sleep(0.01)

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()
        return self

    def stop(self):
        self._stop.set()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Publish fake Muse EEG streams over LSL")
    ap.add_argument("--players", type=int, default=2)
    args = ap.parse_args()
    print(f"Streaming {args.players} fake Muse headset(s) over LSL. Ctrl+C to stop.")
    try:
        MuseSim(args.players).run()
    except KeyboardInterrupt:
        pass
