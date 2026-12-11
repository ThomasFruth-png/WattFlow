import unittest
import basis_v3
import regler as v4
from test_regler import simulate, frame
from wolkentest import run, stats


def steady(module):
    c = module.Controller()
    rows = simulate(c, 0, 60, 700)
    assert rows[-1][2] == 675
    return c


class NetzTest(unittest.TestCase):
    def test_jitter_no_power_changes(self):
        for module, expected in ((v4, 0), (basis_v3, None)):
            c = steady(module)
            heat = 675
            changes = 0
            for t in range(63, 123):
                true_grid = heat - 700
                noise = (-12, 0, 12, 8, 0, -8)[(t - 63) % 6]
                if module is basis_v3:
                    x = module.Inputs(module.Sample(true_grid+noise,0),
                                      module.Sample(heat,0),module.Sample(0,0),
                                      module.Sample(0,0),True)
                else:
                    x = frame(true_grid+noise, heat)
                p = c.update(t, x).watts
                changes += p != heat
                heat = p
            if expected is not None:
                self.assertEqual(changes, expected)
            else:
                self.assertGreater(changes, 0)

    def test_isolated_small_import_ignored(self):
        c = steady(v4)
        self.assertEqual(c.update(63, frame(60, 675)).watts, 675)
        self.assertEqual(c.update(64, frame(-25, 675)).watts, 675)

    def test_persistent_small_import_corrected(self):
        c = steady(v4)
        self.assertEqual(c.update(63, frame(60, 675)).watts, 675)
        self.assertEqual(c.update(64, frame(60, 675)).watts, 675)
        self.assertEqual(c.update(65, frame(60, 675)).watts, 590)

    def test_one_repeated_sample_not_a_persistent_spike(self):
        c = steady(v4)
        self.assertEqual(c.update(63, frame(60, 675)).watts, 675)
        delayed = v4.Inputs(v4.Sample(60,2),v4.Sample(675,0),
                            v4.Sample(0,0),v4.Sample(0,0),True)
        self.assertEqual(c.update(65, delayed).watts, 675)
        self.assertEqual(c.update(66, frame(60, 675)).watts, 590)

    def test_large_import_keeps_fast_brake(self):
        c = steady(v4)
        self.assertEqual(c.update(63, frame(350, 675)).watts, 300)

    def test_measured_battery_discharge_is_not_ignored(self):
        c = steady(v4)
        self.assertEqual(c.update(63, frame(60, 675, b3=-40)).watts, 550)

    def test_wolken_response_stays_fast(self):
        for delays in ((1,0,1),(1,1,2)):
            rows = run(v4,"schnell",*delays)
            self.assertEqual(rows[51][4], 295)
            self.assertEqual(stats(rows)["directions"],0)
            self.assertEqual(stats(rows)["stable_export_w"],25)


if __name__ == "__main__":
    unittest.main()
