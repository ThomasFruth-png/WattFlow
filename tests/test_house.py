"""Known AC balance and meaningful missing data."""
import unittest
from custom_components.elwa_ueberschuss.coordinator import house_power_w
from custom_components.elwa_ueberschuss.regler import Sample, Inputs, Settings


class HouseConsumption(unittest.TestCase):
    def calc(self, pv, grid, heat, b1, b3, *, source_known=True, b3_age=0):
        inputs = Inputs(Sample(grid, 0), Sample(heat, 0), Sample(b1, 0), Sample(b3, b3_age), False)
        return house_power_w(Sample(pv, 0), inputs, Settings(), source_known)

    def test_consumption_without_elwa(self):
        self.assertEqual(self.calc(4800, -25, 2800, 650, 525), 800)
        self.assertEqual(self.calc(0, 18, 1.3, -135, -225), 377)
        self.assertEqual(self.calc(0, 0, 0, 0, 0), 0)

    def test_missing_stale_or_impossible(self):
        self.assertIsNone(self.calc(None, 0, 0, 0, 0))
        self.assertIsNone(self.calc(4800, -25, None, 650, 525))
        self.assertIsNone(self.calc(4800, -25, 2800, 650, 525, b3_age=20))
        self.assertIsNone(self.calc(4800, -25, 2800, 650, 525, source_known=False))
        self.assertIsNone(self.calc(0, -25, 2800, 650, 525))
