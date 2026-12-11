import json
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from custom_components.elwa_ueberschuss.ledger import Ledger, energy_value, price_value

Z=ZoneInfo("Europe/Berlin")
DAY="2026-12-11"
T=datetime.fromisoformat(DAY+"T08:00:00+01:00").timestamp()

class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.x=Ledger(Z)
    def take(self,t,v):
        self.x.observe_meter("import","sensor.grid",T+t,v)
    def update_rate(self,t,v):
        self.x.observe_price(T+t,v)
    def test_fixed_price_edit_does_not_recalculate(self):
        self.update_rate(0,.28)
        self.take(0,100);self.take(600,101)
        self.update_rate(600,.33)
        self.assertAlmostEqual(self.x.days[DAY]["cost"],.28)
        self.take(1200,102)
        self.assertAlmostEqual(self.x.days[DAY]["cost"],.61)
        self.assertEqual(self.x.days[DAY]["tariffs"],{"0.28":1,"0.33":1})
        self.update_rate(1300,.9)
        self.assertAlmostEqual(self.x.days[DAY]["cost"],.61)
    def test_boundary_estimate_disclosed(self):
        self.update_rate(0,.20);self.take(0,10)
        self.update_rate(300,.50);self.take(900,13)
        self.assertAlmostEqual(self.x.days[DAY]["cost"],1.2)
        self.assertEqual(self.x.days[DAY]["estimated"],3)
    def test_unknown_does_not_use_next_price(self):
        self.update_rate(0,None);self.take(0,4);self.take(300,5)
        self.update_rate(300,-.1);self.take(600,6)
        d=self.x.days[DAY]
        self.assertEqual(d["unpriced"],1)
        self.assertEqual(d["cost"],-.1)
    def test_restart_unknown_does_not_use_current_quote(self):
        self.update_rate(0,.28);self.take(0,100);self.take(600,101)
        self.x=Ledger(Z,json.loads(json.dumps(self.x.snapshot())))
        self.update_rate(1200,.75);self.take(1200,102)
        self.assertAlmostEqual(self.x.days[DAY]["cost"],.28)
        self.assertEqual(self.x.days[DAY]["unpriced"],1)
        self.take(1500,103)
        self.assertAlmostEqual(self.x.days[DAY]["cost"],1.03)
    def test_midnight_and_dst_split(self):
        t=datetime.fromisoformat("2026-10-25T23:55:00+01:00").timestamp()
        self.x.observe_price(t,.30)
        self.x.observe_meter("import","x",t,100)
        self.x.observe_meter("import","x",t+600,102)
        for day in ("2026-10-25","2026-10-26"):
            self.assertAlmostEqual(self.x.days[day]["cost"],.30)
            self.assertAlmostEqual(self.x.days[day]["energy"]["import"],1)
    def test_reset_and_source_swap_are_new_baselines(self):
        self.update_rate(0,.28);self.take(0,100);self.take(600,101)
        self.take(700,0)
        self.x.observe_meter("import","different",T+800,10000)
        self.x.observe_meter("import","different",T+1400,10001)
        d=self.x.days[DAY]
        self.assertEqual(d["energy"]["import"],2)
        self.assertEqual(d["gaps"],1)
    def test_units_zero_and_negative_rate(self):
        self.assertEqual(price_value(29.5,"ct/kWh"),.295)
        self.assertEqual(price_value("0","€/kWh"),0)
        self.assertIsNone(price_value(30,"W"))
        self.assertAlmostEqual(energy_value(2800,"Wh"),2.8)
        self.assertIsNone(energy_value(750,"W"))
        self.x.observe_meter("export","x",T,0)
        self.x.observe_meter("export","x",T+30,0)
        self.assertEqual(self.x.days[DAY]["energy"]["export"],0)
    def test_gap_and_repeated_report(self):
        self.update_rate(0,.28);self.take(0,100);self.take(1801,101);self.take(1801,101)
        self.assertEqual(self.x.days[DAY]["gaps"],1)
        self.assertEqual(self.x.days[DAY]["energy"]["import"],1)
        self.assertEqual(self.x.days[DAY]["unpriced"],1)
