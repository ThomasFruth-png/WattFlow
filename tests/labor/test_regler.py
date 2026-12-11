import random
import unittest
from dataclasses import replace
from regler import Controller, Sample, Inputs


def frame(grid=-200, heater=0, b1=0, b3=0, ready=True):
    return Inputs(Sample(grid, 0), Sample(heater, 0), Sample(b1, 0), Sample(b3, 0), ready)


def simulate(c, start, end, spare, heater=0, b1=0, b3=0):
    """Einfache Leistungsbilanz. spare = freier Export OHNE ELWA, Akkus laufen."""
    result = []
    for t in range(start, end + 1, 3):
        current = c.update(t, frame(heater - spare, heater, b1, b3))
        result.append((t, heater, current.watts, current.reason))
        heater = current.watts
    return result


class TestController(unittest.TestCase):
    def test_start_200(self):
        rows = simulate(Controller(), 0, 60, 200)
        self.assertEqual(next(row[0] for row in rows if row[2]), 12)
        self.assertEqual(rows[-1][2], 175)

    def test_short_pv_bursts_do_not_start(self):
        c = Controller()
        for t, grid in enumerate([-220, -240, -210, -160] * 8):
            self.assertEqual(c.update(t, frame(grid)).watts, 0)

    def test_large_cloud_closes_loop(self):
        c = Controller()
        hot = simulate(c, 0, 60, 2500)[-1][2]
        self.assertEqual(hot, 2475)
        after = simulate(c, 63, 66, 350, heater=hot)
        self.assertEqual(after[0][2], 325)
        self.assertEqual(after[1][2], 325)

    def test_accu_charging_can_keep_working(self):
        rows = simulate(Controller(), 0, 60, 550, b1=500, b3=500)
        self.assertEqual(rows[-1][2], 525)  # verbleibender Export, kein Abzug doppelter Ladung

    def test_batt_full_to_recharge(self):
        c = Controller()
        hot = simulate(c, 0, 60, 1500)[-1][2]
        self.assertGreater(hot, 1000)
        self.assertEqual(c.update(63, frame(hot - 200, hot, 650, 650)).watts, 175)

    def test_battery_discharge_is_never_hidden_by_other_battery_charging(self):
        c = Controller()
        watts = simulate(c, 0, 48, 1500)[-1][2]
        result = c.update(51, frame(0, watts, 400, -160))
        self.assertEqual(result.watts, watts - 185)
        self.assertIn("Akkuabzug", result.reason)

    def test_no_start_from_battery_only(self):
        c = Controller()
        for t in range(0, 60, 3):
            self.assertEqual(c.update(t, frame(-300, b1=-300)).watts, 0)

    def test_discharge_does_not_block_real_pv_export(self):
        # 550 W Export vor ELWA, davon 150 W Akku, also 400 W reales PV-Budget
        # und 375 W nach Reserve. Ladeleistung des anderen Akkus ist schon erfasst.
        rows = simulate(Controller(), 0, 60, 550, b1=200, b3=-150)
        self.assertEqual(rows[-1][2], 375)
        self.assertEqual(550 - rows[-1][2], 175)

    def test_positive_grid_import_is_subtracted_even_while_heating(self):
        c = Controller()
        hot = simulate(c, 0, 60, 1000)[-1][2]
        self.assertGreater(hot, 600)
        # 600 W Istleistung / 300 W Import: nur 300 W frei vor Reserve.
        r = c.update(63, frame(300, 600))
        self.assertEqual(r.watts, 275)

    def test_near_zero_without_battery(self):
        for spare in (220, 500, 930, 1900, 3451):
            with self.subTest(spare=spare):
                rows = simulate(Controller(), 0, 120, spare)
                export = spare - rows[-1][2]
                self.assertGreaterEqual(export, 25)
                self.assertLess(export, 35)

    def test_small_unrelated_discharge_without_export_does_not_sustain_heating(self):
        c = Controller()
        simulate(c, 0, 60, 500)
        self.assertEqual(c.update(63, frame(-5, 65, -30, 0)).watts, 0)

    def test_one_stale_sensor_forces_stop_and_requalification(self):
        for name in ("grid", "heater", "batt_l1", "batt_l3"):
            with self.subTest(sensor=name):
                c = Controller()
                hot = simulate(c, 0, 48, 1500)[-1][2]
                f = frame(-100, hot)
                stale = replace(f, **{name: Sample(getattr(f, name).value, 30)})
                self.assertEqual(c.update(51, stale).watts, 0)
                self.assertEqual(c.update(54, frame(-2000)).reason, "Wiederanlaufpause")
                self.assertEqual(c.update(63, frame(-2000)).watts, 0)

    def test_missing_not_zero_and_invalid(self):
        for value in (None, float('nan'), float('inf'), -90000):
            self.assertEqual(Controller().update(0, frame(grid=value)).watts, 0)

    def test_temperature_and_status_override(self):
        for ready in (False, None):
            c = Controller()
            hot = simulate(c, 0, 48, 1500)[-1][2]
            self.assertEqual(c.update(51, frame(-600, hot, ready=ready)).watts, 0)

    def test_delay_causes_pause_not_jump(self):
        c = Controller()
        hot = simulate(c, 0, 48, 1500)[-1][2]
        self.assertEqual(c.update(60, frame(-600, hot)).watts, 0)

    def test_raise_waits_for_real_power(self):
        c = Controller()
        for t in range(0, 30, 3):
            r = c.update(t, frame(-500, 0))
        self.assertEqual(r.watts, 75)
        self.assertIn("Istleistung", r.reason)

    def test_3500_ceiling_and_no_command_over_observed_budget(self):
        c = Controller()
        for t, _, watts, _ in simulate(c, 0, 120, 6000):
            self.assertLessEqual(watts, 3500)
        self.assertEqual(watts, 3500)
        rnd = random.Random(4200)
        for t in range(123, 1230, 3):
            row = frame(rnd.uniform(-2000, 2000), rnd.uniform(0, 3500),
                        rnd.uniform(-400, 1800), rnd.uniform(-400, 1800))
            r = c.update(t, row)
            if r.budget_w is not None:
                self.assertLessEqual(r.watts, r.budget_w)
            self.assertGreaterEqual(r.watts, 0)

    def test_no_ramp_jump_on_boot_even_when_power_meter_says_heating(self):
        c = Controller()
        self.assertEqual(c.update(0, frame(-400, 600)).watts, 0)

    def test_clock_must_increase(self):
        c = Controller()
        c.update(6, frame())
        with self.assertRaises(ValueError):
            c.update(6, frame())


if __name__ == "__main__":
    unittest.main()
