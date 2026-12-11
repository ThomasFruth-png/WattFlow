import unittest
import basis_v2 as v2
import regler as v3
from wolkentest import run, stats


class WolkenTest(unittest.TestCase):
    def test_runs_down_on_first_grid_update(self):
        for delay_case in ((1, 0, 1), (1, 1, 2)):
            rows = run(v3, "schnell", *delay_case)
            self.assertEqual(rows[49][4], 1225)
            self.assertEqual(rows[50][4], 1225)  # noch kein neuer Shelly-Wert
            self.assertEqual(rows[51][4], 295)
            self.assertEqual(rows[51 + delay_case[2]][2], 295)

    def test_two_second_sunbreak_not_chased(self):
        for delay_case in ((1, 0, 1), (1, 1, 2)):
            rows = run(v3, "schnell", *delay_case)
            self.assertEqual(stats(rows)["directions"], 0)
            self.assertEqual({r[4] for r in rows[52:110]}, {295})

    def test_short_pulses_do_not_break_zero_export_on_return_to_sun(self):
        for profile in ("schnell", "mittel", "stufen"):
            for delay_case in ((1, 0, 1), (1, 1, 2)):
                rows = run(v3, profile, *delay_case)
                self.assertEqual({r[3] for r in rows[-20:]}, {-25})

    def test_lag_case_improves_both_import_and_command_reversals(self):
        baseline = stats(run(v2, "schnell", 1, 1, 2))
        new = stats(run(v3, "schnell", 1, 1, 2))
        self.assertLess(new["import_wh"], baseline["import_wh"])
        self.assertLess(new["directions"], baseline["directions"])


if __name__ == "__main__":
    unittest.main()
