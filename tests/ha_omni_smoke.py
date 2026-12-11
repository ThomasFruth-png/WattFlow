"""Existing setup + options + real HA sensor attributes, no battery connections."""
import asyncio
from importlib.metadata import version
from pathlib import Path
import tempfile
import shutil
import sys

from homeassistant import bootstrap, loader
from homeassistant.core import HomeAssistant
from homeassistant.const import EVENT_CALL_SERVICE
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er

from ha_smoke import MEASURE, BATTERIES, TUNING, submit, report

DOMAIN = "elwa_ueberschuss"


async def main():
    source = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="elwa-omni-test-") as work:
        root = Path(work)
        shutil.copytree(source/"custom_components",root/"custom_components")
        sys.path.insert(0,str(root))
        hass = HomeAssistant(work)
        loader.async_setup(hass)
        try:
            assert await bootstrap.async_from_config_dict({"homeassistant":{}},hass) is not None
            await hass.async_start()
            calls = []
            hass.bus.async_listen(EVENT_CALL_SERVICE,
                                 lambda e: calls.append((e.data["domain"],e.data["service"])))
            report(hass)
            flow = await hass.config_entries.flow.async_init(DOMAIN,context={"source":SOURCE_USER})
            for vals in (MEASURE,BATTERIES,TUNING,{},{"confirm":True}):
                flow = await submit(hass, flow, vals)
            await hass.async_block_till_done()
            assert flow["type"] is FlowResultType.CREATE_ENTRY, flow
            entry = flow["result"]
            entities = er.async_get(hass)
            devices = dr.async_get(hass)
            target = entities.async_get_entity_id("sensor",DOMAIN,entry.entry_id+"_target")
            cfg_before = dict(entry.data)
            l1 = devices.async_get_or_create(config_entry_id=entry.entry_id,identifiers={("omnibattery","10.0.0.1_502")},name="Marstek L1")
            l3 = devices.async_get_or_create(config_entry_id=entry.entry_id,identifiers={("omnibattery","10.0.0.3_502")},name="Marstek L3")
            system = devices.async_get_or_create(config_entry_id=entry.entry_id,identifiers={("omnibattery","marstek_venus_system")},name="Omnibattery System")

            def register(domain, platform, key, name, device=None, **kw):
                return entities.async_get_or_create(domain,platform,key,suggested_object_id=name,
                    device_id=device.id if device else None,**kw)

            def battery(eid):
                return next(d for d in hass.states.get(target).attributes["battery_sources"] if d["entity"]==eid)

            # Simulate the real collision/suffix and a renamed metric. Resolve by full unique ID.
            register("sensor","template","occupied","speicher_l1_ac_power",l1)
            ac_1 = register("sensor","omnibattery","10.0.0.1_502_ac_power","speicher_l1_ac_power",l1)
            ac_3 = register("sensor","omnibattery","10.0.0.3_502_ac_power","speicher_l3_ac_power",l3)
            assert ac_1.entity_id=="sensor.speicher_l1_ac_power_2", ac_1.entity_id
            soc_1 = register("sensor","omnibattery","10.0.0.1_502_battery_soc","pack_xyz_1",l1)
            soc_3 = register("sensor","omnibattery","10.0.0.3_502_battery_soc","pack_xyz_3",l3)
            manual = register("switch","omnibattery","10.0.0.1_502_battery_manual_mode","handbetrieb_speicher",l1)
            temp = register("sensor","omnibattery","10.0.0.1_502_internal_temperature","disabled_temp",l1,
                            disabled_by=er.RegistryEntryDisabler.USER)
            foreign = register("sensor","modbus","10.0.0.1_502_battery_voltage","foreign_volts",l1)
            misleading = register("sensor","omnibattery","10.0.0.1_502_battery_voltage_pack_1","similar_battery_voltage",l1)
            aggregate = register("sensor","omnibattery","marstek_venus_system_ac_power","sum_of_batteries",system)
            hass.states.async_remove("sensor.test_batt_3")  # back the existing ID with a registry entry
            direct = register("sensor","omnibattery","10.0.0.3_502_battery_power","test_batt_3",l3)
            assert direct.entity_id=="sensor.test_batt_3"
            report(hass)
            await hass.async_block_till_done()

            assert "omni" not in battery("sensor.test_batt_1")
            assert battery("sensor.test_batt_3")["omni"]=={"ac_power":ac_3.entity_id,"battery_soc":soc_3.entity_id}
            assert battery("sensor.test_batt_3")["inverted"] is True

            chosen={"power_source":"sensor.test_batt_1","omni_ac_power":ac_1.entity_id}
            conflict={"power_source":"sensor.test_batt_2","omni_ac_power":ac_1.entity_id}
            opt=await hass.config_entries.options.async_init(entry.entry_id)
            schema=opt["data_schema"].schema
            pair_selector=next(field for name,field in schema.items() if name.schema=="omni_pairs").serialize()
            options=pair_selector["selector"]["object"]["fields"]["omni_ac_power"]["selector"]["entity"]["include_entities"]
            assert set(options)=={ac_1.entity_id, ac_3.entity_id}, options
            wrong=await hass.config_entries.options.async_configure(opt["flow_id"],{"omni_pairs":[chosen,conflict]})
            assert wrong["errors"]["omni_pairs"]=="invalid_omni_pair",wrong
            wrong=await hass.config_entries.options.async_configure(opt["flow_id"],{"omni_pairs":[{"power_source":"sensor.test_batt_1","omni_ac_power":ac_3.entity_id}]})
            assert wrong["errors"]["omni_pairs"]=="invalid_omni_pair",wrong
            good=await hass.config_entries.options.async_configure(opt["flow_id"],{"omni_pairs":[chosen]})
            assert good["type"] is FlowResultType.CREATE_ENTRY,good
            await hass.async_block_till_done()
            assert entry.options["omni_pairs"][0]["omni_ac_power"]==ac_1.id
            assert dict(entry.data)==cfg_before
            assert battery("sensor.test_batt_1")["omni"]=={
                "ac_power":ac_1.entity_id,"battery_soc":soc_1.entity_id,"battery_manual_mode":manual.entity_id,
            }
            assert "omni" not in battery("sensor.test_batt_2")
            assert battery("sensor.test_batt_1")["entity"]=="sensor.test_batt_1"
            assert battery("sensor.test_batt_1")["inverted"] is False
            assert not calls, calls

            renamed = entities.async_update_entity(ac_1.entity_id,new_entity_id="sensor.renamed_omni_power")
            await hass.async_block_till_done()
            assert battery("sensor.test_batt_1")["omni"]["ac_power"]==renamed.entity_id
            opt=await hass.config_entries.options.async_init(entry.entry_id)
            ui=next(k for k in opt["data_schema"].schema if k.schema=="omni_pairs")
            assert ui.description["suggested_value"]==[
                {"power_source":"sensor.test_batt_1","omni_ac_power":renamed.entity_id}]
            kept=await hass.config_entries.options.async_configure(opt["flow_id"],{})
            assert kept["type"] is FlowResultType.CREATE_ENTRY,kept
            await hass.async_block_till_done()
            assert entry.options["omni_pairs"][0]["omni_ac_power"]==ac_1.id
            assert battery("sensor.test_batt_1")["omni"]["ac_power"]==renamed.entity_id
            opt=await hass.config_entries.options.async_init(entry.entry_id)
            cleared=await hass.config_entries.options.async_configure(opt["flow_id"],{"omni_pairs":[]})
            assert cleared["type"] is FlowResultType.CREATE_ENTRY,cleared
            await hass.async_block_till_done()
            assert "omni" not in battery("sensor.test_batt_1")
            assert battery("sensor.test_batt_3")["omni"]["ac_power"]==ac_3.entity_id
            assert not calls,calls
            print("HA Core",version("homeassistant"),": OmniBattery-Geräteabgleich inkl. Suffix-ID, lesende Diagnose, Options-Zuordnung, Doppelbelegungsschutz, Umbenennung und keine Service-/Gerätebefehle: PASS")
        finally:
            await hass.async_stop()


if __name__=="__main__":
    asyncio.run(main())
