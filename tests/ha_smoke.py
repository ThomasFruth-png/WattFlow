"""Wizard, reconfiguration, SOC and multiple batteries on a real HA Core, no hardware."""
import asyncio
from importlib.metadata import version
from pathlib import Path
import tempfile
import shutil
import sys

from homeassistant import bootstrap, loader
from homeassistant.core import HomeAssistant
from homeassistant.const import EVENT_CALL_SERVICE
from homeassistant.config_entries import SOURCE_USER, SOURCE_RECONFIGURE, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType

DOMAIN = "elwa_ueberschuss"
MEASURE = dict(grid="sensor.test_grid", heater="sensor.test_heater",
               pv="sensor.test_pv", ready="binary_sensor.test_freigabe", temperature="sensor.test_tank")
BATTERIES = dict(storage=True, batt_charge_positive=["sensor.test_batt_1", "sensor.test_batt_2"],
                 batt_discharge_positive=["sensor.test_batt_3"], soc_sources=["sensor.test_soc"],
                 min_soc_pct=80, battery_max_age_s=12)
TUNING = dict(profile="balanced", reserve_w=25, start_export_w=200,min_heat_w=75,max_w=3500)


DAILY=dict(energy_import="sensor.test_import_daily",energy_export="sensor.test_export_daily",
           energy_heater="sensor.test_heater_daily",energy_pv="sensor.test_pv_daily")


def report(hass, third=0, soc=88):
    for k,v,u in (("test_grid",-500,"W"),("test_heater",0,"W"),("test_pv",2.2,"kW"),
                  ("test_batt_1",500,"W"),("test_batt_2",500,"W"),("test_batt_3",third,"W"),
                  ("test_soc",soc,"%"),("test_tank",51.8,"°C")):
        hass.states.async_set("sensor."+k,str(v),{"unit_of_measurement":u})
    hass.states.async_set(MEASURE["ready"], "on")
    for key,value,unit in (("energy_import",1.24,"kWh"),("energy_export",2900,"Wh"),
                           ("energy_heater",3.26,"kWh"),("energy_pv",0.014,"MWh")):
        hass.states.async_set(DAILY[key],str(value),{"unit_of_measurement":unit})
    hass.states.async_set("sensor.test_wrong_energy", "365", {"unit_of_measurement":"W"})


async def submit(hass, result, data):
    return await hass.config_entries.flow.async_configure(result["flow_id"], data)


async def main():
    source=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="elwa-actual-ha-test-") as work:
        root=Path(work)
        shutil.copytree(source/"custom_components",root/"custom_components")
        sys.path.insert(0,str(root))
        hass=HomeAssistant(work)
        loader.async_setup(hass)
        try:
            assert await bootstrap.async_from_config_dict({"homeassistant":{}},hass) is not None
            await hass.async_start()
            calls=[]
            hass.bus.async_listen(EVENT_CALL_SERVICE,
                                  lambda e: calls.append((e.data["domain"],e.data["service"])))
            report(hass)
            flow=await hass.config_entries.flow.async_init(DOMAIN,context={"source":SOURCE_USER})
            assert flow["step_id"]=="user",flow
            invalid=await submit(hass,flow,{**MEASURE,"heater":MEASURE["grid"]})
            assert invalid["errors"]["base"]=="duplicate_sources",invalid
            flow=await submit(hass,flow,MEASURE)
            assert flow["step_id"]=="batteries",flow
            invalid=await submit(hass,flow,{"storage":True})
            assert invalid["errors"]["base"]=="need_batt_power",invalid
            invalid=await submit(hass,flow,{**BATTERIES,"soc_sources":[]})
            assert invalid["errors"]["base"]=="need_soc",invalid
            flow=await submit(hass,flow,BATTERIES)
            assert flow["step_id"]=="tuning"
            invalid=await submit(hass,flow,{**TUNING,"start_export_w":99})
            assert invalid["errors"]["base"]=="low_start_threshold",invalid
            flow=await submit(hass,flow,TUNING)
            assert flow["step_id"]=="daily_energy"
            duplicate=await submit(hass,flow,{**DAILY,"energy_house":DAILY["energy_heater"]})
            assert duplicate["errors"]["base"]=="duplicate_sources",duplicate
            wrong=await submit(hass,flow,{**DAILY,"energy_house":"sensor.test_wrong_energy"})
            assert wrong["errors"]["energy_house"]=="need_energy_unit",wrong
            flow=await submit(hass,flow,DAILY)
            assert flow["description_placeholders"]["daily_count"]=="4",flow
            assert flow["step_id"]=="review" and "2200 W" in flow["description_placeholders"]["pv"],flow
            assert "Einspeisung" in flow["description_placeholders"]["grid"],flow
            invalid=await submit(hass,flow,{"confirm":False})
            assert invalid["errors"]["base"]=="need_confirmation",invalid
            result=await submit(hass,flow,{"confirm":True})
            await hass.async_block_till_done()
            assert result["type"] is FlowResultType.CREATE_ENTRY, result
            entry=result["result"]
            assert entry.state is ConfigEntryState.LOADED,entry.state
            sensors=[e for e in hass.states.async_all("sensor") if "elwa_uberschuss" in e.entity_id or "elwa_ueberschuss" in e.entity_id]
            target=next(e.entity_id for e in sensors if e.attributes.get("mode")=="shadow")
            budget=next(e.entity_id for e in sensors if "heizbudget" in e.entity_id)
            assert hass.states.get(budget).state=="475"
            assert len(hass.states.get(target).attributes["battery_sources"])==3
            assert hass.states.get(target).attributes["daily_energy_sources"]==DAILY
            # One reversed battery reports discharge while the other two charge.
            report(hass,third=150)
            await entry.runtime_data.async_refresh()
            assert hass.states.get(budget).state=="325",hass.states.get(budget)
            report(hass,soc=69)
            await entry.runtime_data.async_refresh()
            assert hass.states.get(target).state=="0"
            assert "Akkuvorrang" in hass.states.get(target).attributes["reason"]
            for _ in range(30):
                await asyncio.sleep(.8)
                report(hass)
                if float(hass.states.get(target).state) > 0:
                    break
            assert float(hass.states.get(target).state)>0,hass.states.get(target)
            hass.states.async_set(MEASURE["grid"],"unavailable",{"unit_of_measurement":"W"})
            await entry.runtime_data.async_refresh()
            assert hass.states.get(target).state=="0" and not hass.states.get(target).attributes["data_valid"]
            assert hass.states.get(budget).state=="unknown"

            report(hass)
            change=await hass.config_entries.flow.async_init(
                DOMAIN,context={"source":SOURCE_RECONFIGURE,"entry_id":entry.entry_id})
            assert change["step_id"]=="reconfigure",change
            change=await submit(hass,change,{"grid":MEASURE["grid"],"heater":MEASURE["heater"]})
            change=await submit(hass,change,{"storage":False})
            change=await submit(hass,change,{**TUNING,"profile":"fast","reserve_w":50})
            assert change["step_id"]=="daily_energy",change
            # Clear all previously selected day meters through Reconfigure.
            change=await submit(hass,change,{})
            assert change["description_placeholders"]["daily_count"]=="0",change
            change=await submit(hass,change,{"confirm":True})
            await hass.async_block_till_done()
            assert change["type"] is FlowResultType.ABORT and change["reason"]=="reconfigure_successful",change
            assert len(hass.config_entries.async_entries(DOMAIN))==1
            r=hass.states.get(target)
            assert r.attributes["profile"]=="Schnell" and r.attributes["pv_sensor"] is None
            assert r.attributes["battery_sources"]==[] and r.attributes["reserve_w"]==50
            assert r.attributes["daily_energy_sources"]=={}
            assert entry.runtime_data.shadow.core.c.rise_w_s==180
            assert not any(d in {"modbus","rest_command","switch","number","input_number"}
                           for d,s in calls),calls
            assert await hass.config_entries.async_unload(entry.entry_id)
            assert hass.states.get(target).state=="unavailable"
            print("HA Core",version("homeassistant"),": 5 Schritte inkl. optionaler Tageszähler, Mehrfach-Akkus, Vorzeichen, SOC-Sperre, Datenfehler, Profilwechsel per Reconfigure, keine Gerätebefehle, Entladen: PASS")
        finally:
            await hass.async_stop()


if __name__=="__main__":
    asyncio.run(main())
