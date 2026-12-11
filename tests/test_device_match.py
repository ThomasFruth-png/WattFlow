"""Device match never assigns a SOC by list order or to the wrong device."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from custom_components.elwa_ueberschuss.coordinator import battery_source_details


class BatteryMatch(unittest.TestCase):
    def test_device_ids_and_ambiguity(self):
        def ent(d):
            return SimpleNamespace(device_id=d)
        entities={"sensor.ac_1":ent("L1"),"sensor.ac_3":ent("L3"),
                  "sensor.soc_1":ent("L1"),"sensor.soc_3":ent("L3"),
                  "sensor.soc_dup":ent("L3"),"sensor.unrelated":ent("other")}
        devices={"L1":SimpleNamespace(name_by_user="Marstek L1",name="Battery A"),
                 "L3":SimpleNamespace(name_by_user=None,name="Marstek L3")}
        sources=[("sensor.ac_1",True),("sensor.ac_3",True),("sensor.unregistered",False)]
        cfg={"soc_sources":["sensor.soc_3","sensor.unrelated","sensor.soc_1"]}
        with patch("homeassistant.helpers.entity_registry.async_get",return_value=SimpleNamespace(async_get=entities.get)), patch(
                "homeassistant.helpers.device_registry.async_get",return_value=SimpleNamespace(async_get=devices.get)):
            normal=battery_source_details(None,cfg,sources)
            self.assertEqual(normal[0]["label"],"Marstek L1")
            self.assertEqual(normal[0]["soc_entity"],"sensor.soc_1")
            self.assertEqual(normal[1]["soc_entity"],"sensor.soc_3")
            self.assertNotIn("soc_entity",normal[2])
            cfg["soc_sources"].append("sensor.soc_dup")
            ambiguous=battery_source_details(None,cfg,sources)
            self.assertNotIn("soc_entity",ambiguous[1])


if __name__=="__main__":
    unittest.main()
