import unittest
from unittest.mock import Mock, patch

from hub import Hub


class BatteryTest(unittest.TestCase):
    @patch("hub.pylsl.StreamInlet")
    def test_pairing_drop_and_recovery(self, factory):
        hub = Hub()

        def stream(device, uid):
            info = Mock()
            info.name.return_value = f"Muse-BATTERY ({device})"
            info.uid.return_value = uid
            info.type.return_value = "Battery"
            info.channel_count.return_value = 1
            return info

        left, right, new = Mock(), Mock(), Mock()
        factory.side_effect = [left, right, new]
        left.pull_chunk.side_effect = [([[0]], []), RuntimeError("lost")]
        right.pull_chunk.return_value = ([[72.6], [float("nan")], [110]], [])
        new.pull_chunk.return_value = ([[98]], [])
        a, b = "Muse-EEG (A)", "Muse-EEG (B)"
        hub.discover_power([stream("A", "1"), stream("B", "2")])
        values = hub.battery_snapshot()
        self.assertEqual(values[a]["percent"], 0)
        self.assertEqual(values[b]["percent"], 73)
        hub.power[a] = (0, hub.power[a][1] - 76)
        self.assertFalse(hub.battery_snapshot()[a]["fresh"])
        self.assertNotIn(a, hub.power_inlets)
        hub.discover_power([stream("B", "2"), stream("A", "3")])
        self.assertEqual(hub.battery_snapshot()[a], {"percent": 98, "fresh": True})
        self.assertEqual(factory.call_count, 3)

    def test_timeout_does_not_block_updates(self):
        import pylsl
        hub = Hub()
        broken = Mock(cal=None)
        broken.pull.side_effect = pylsl.util.TimeoutError("timeout")
        hub.headsets["lost"] = broken
        hub.power["other"] = (65, 0)
        frame = hub.snapshot()
        self.assertEqual(frame["players"], [])
        self.assertEqual(frame["batteries"]["other"]["percent"], 65)
        broken.close.assert_called_once()

    def test_launcher_restores_completed_calibration_and_charge(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory, patch.dict(
                "os.environ", MINDGYM_SESSION=directory):
            hub = Hub()
            hub.headsets["one"] = Mock(cal={"alpha": [1, 2]})
            hub.power["one"] = (17, 0)
            hub.save_session()
            restored = Hub()
            self.assertEqual(restored.saved_cal["one"]["alpha"], [1, 2])
            reading = restored.battery_snapshot()["one"]
            self.assertEqual(reading, {"percent": 17, "fresh": False})

    def test_brain_selects_the_requested_headset_or_waits(self):
        import time
        hub = Hub()
        hub.next_sample = float("inf")
        for name in ("A", "B"):
            h = Mock(last_seen=time.time(), cal=None, cols=[1], ok=None)
            h.name = name
            h.markers.return_value = None
            h.connectivity.return_value = {"band": "alpha"}
            hub.headsets[name] = h
        opts = ("alpha", "alpha", "plv")
        hub.conn_opts = {key: (*opts, key) for key in ("", "B", "missing")}
        hub.ticks = 4
        hub.snapshot()
        self.assertEqual(hub.conn[(*opts, "")]["headset"], "A")
        self.assertEqual(hub.conn[(*opts, "B")]["headset"], "B")
        self.assertIsNone(hub.conn[(*opts, "missing")])
