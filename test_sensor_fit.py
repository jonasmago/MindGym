import unittest

import numpy as np

from hub import Headset, LAYOUTS, RAIL, clean_filter


class SensorFitTest(unittest.TestCase):
    def test_quality_categories_and_recovery(self):
        h = Headset.__new__(Headset)
        h.fs = 256
        h.sos = clean_filter(h.fs)
        h.layout = LAYOUTS[4]
        h.cols = h.layout.marker_cols
        t = np.arange(h.fs * 5) / h.fs
        wave = np.sin(2 * np.pi * 10 * t)
        h.buf = np.column_stack([wave * 10, wave * 200, wave * 0, wave * 10])
        h.buf[-100, 3] = RAIL
        self.assertIsNotNone(h.signal(2))
        self.assertEqual(h.sensor_issues, {'AF7': 'noisy', 'AF8': 'flat', 'TP10': 'clipped'})
        self.assertEqual(h.ok.tolist(), [True, False, False, False])
        h.buf[:] = wave[:, None] * 10
        self.assertIsNotNone(h.signal(2))
        self.assertEqual(h.sensor_issues, {})
        self.assertTrue(h.ok.all())
