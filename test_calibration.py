import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from hub import Hub, RANGES


class CalibrationTest(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ, MINDGYM_SESSION=""):
            self.hub = Hub()
        self.clock = 0.
        self.a, self.b = [SimpleNamespace(
            name=name, cal=None, ts=[0], last_seen=0,
            score_now={k: .4 for k in RANGES}) for name in ("A", "B")]
        self.hub.headsets = {"a": self.a, "b": self.b}
        for clock in ("monotonic", "time"):
            mocked = patch("hub.time." + clock, side_effect=lambda: self.clock)
            mocked.start()
            self.addCleanup(mocked.stop)

    def tick(self, n):
        for _ in range(n):
            self.clock += .25
            for h in self.hub.headsets.values():
                h.ts = [self.clock]
                h.last_seen = self.clock
            state = self.hub.calibration_state()
        return state

    def test_pair_independent_progress_and_reconnect(self):
        self.hub.start_calibration(30)
        self.assertEqual(self.tick(20)["remaining"], 30)
        self.tick(8)
        del self.hub.headsets["b"]
        state = self.tick(112)
        self.assertEqual([p["state"] for p in state["tracks"]], ["ready", "offline"])
        self.assertIsNotNone(self.a.cal)
        self.assertIsNone(self.b.cal)
        self.hub.headsets["b"] = self.b
        self.assertEqual(self.tick(113)["result"], "done")
        self.assertIsNotNone(self.b.cal)

    def test_repeated_buffers_bad_signal_and_timeout(self):
        self.hub.start_calibration(30, names=["A"])
        self.tick(28)
        for _ in range(40):
            self.assertEqual(self.hub.calibration_state()["remaining"], 28)
        self.a.score_now = None
        self.assertEqual(self.tick(120)["tracks"][0]["state"], "fit")
        self.assertEqual(self.tick(360)["result"], "timeout")
        self.assertIsNone(self.a.cal)

    def test_closed_preserves_open_and_standby(self):
        self.a.cal = {"alpha": [.7, 1]}
        self.hub.start_calibration(30, "closed", ["A"])
        self.tick(30)
        self.a.score_now = {k: 5 for k in RANGES}
        self.tick(1)
        self.a.score_now = {k: .4 for k in RANGES}
        self.assertEqual(self.tick(109)["result"], "done")
        self.assertEqual(self.hub.closed_cal["a"]["alpha"][0], .4)
        self.assertNotIn("b", self.hub.closed_cal)
        self.assertIsNone(self.b.cal)
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, MINDGYM_SESSION=folder):
            hub = Hub()
            hub.headsets = self.hub.headsets
            hub.closed_cal = self.hub.closed_cal
            hub.save_session()
            restored = Hub()
            self.assertEqual(restored.closed_cal["a"]["alpha"][0], .4)
            self.assertEqual(restored.saved_cal["a"]["alpha"][0], .7)
        self.hub.reset_calibration("closed", ["A"])
        self.assertFalse(self.hub.closed_cal)
        self.assertEqual(self.a.cal["alpha"][0], .7)
