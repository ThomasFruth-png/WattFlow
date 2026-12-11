"""HA end-to-end handover with fake Modbus actions (no system connection)."""
import asyncio
from importlib.metadata import version
from pathlib import Path
import tempfile
import shutil
import sys
from unittest.mock import patch

from homeassistant import bootstrap, loader
from homeassistant.core import Context, HomeAssistant
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import entity_registry

from ha_smoke import MEASURE, BATTERIES, TUNING, submit, report

DOMAIN = "elwa_ueberschuss"


async def main():
    source=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="elwa-control-fake-ha-") as work:
        root=Path(work)
        shutil.copytree(source/"custom_components",root/"custom_components")
        sys.path.insert(0,str(root))
        hass=HomeAssistant(work)
        loader.async_setup(hass)
        try:
            assert await bootstrap.async_from_config_dict({"homeassistant":{}},hass) is not None
            await hass.async_start()
            from custom_components.elwa_ueberschuss import coordinator as co
            from custom_components.elwa_ueberschuss.active import LEGACY_WRITERS
            registry=entity_registry.async_get(hass)
            legacy=[registry.async_get_or_create("automation","automation",key,
                        suggested_object_id=key).entity_id for key in LEGACY_WRITERS]
            for eid in legacy:
                hass.states.async_set(eid,"on",{"current":0})
            readback=registry.async_get_or_create("sensor","modbus","elwa_modbus_leistungsvorgabe",
                        suggested_object_id="elwa_modbus_leistungsvorgabe").entity_id
            writes=[]
            async def simulated_modbus(service):
                assert set(service.data)=={"hub","slave","address","value"}
                assert (service.data["hub"], service.data["slave"], service.data["address"])==("elwa_modbus",1,1000)
                watts=service.data["value"]
                writes.append(watts)
                hass.states.async_set(readback,str(watts),{"unit_of_measurement":"W"})
            hass.services.async_register("modbus","write_register",simulated_modbus)
            hass.states.async_set(readback,"0",{"unit_of_measurement":"W"})
            flow=await hass.config_entries.flow.async_init(DOMAIN,context={"source":SOURCE_USER})
            report(hass)
            for vals in (MEASURE,BATTERIES,TUNING,{},{"confirm":True}):
                flow=await submit(hass, flow, vals)
            await hass.async_block_till_done()
            assert flow["type"] is FlowResultType.CREATE_ENTRY,flow
            entry=flow["result"]
            eid=registry.async_get_entity_id("switch",DOMAIN,entry.entry_id+"_automatic")
            assert eid and hass.states.is_state(eid,"off")
            async def switch(on):
                await hass.services.async_call("switch","turn_on" if on else "turn_off",
                                               {"entity_id":eid},blocking=True)
            async def must_block(phrase):
                try:
                    await switch(True)
                except HomeAssistantError as e:
                    assert phrase in str(e),e
                else:
                    raise AssertionError("arming unexpectedly allowed")
            await must_block("Übergabe")
            opt=await hass.config_entries.options.async_init(entry.entry_id)
            wrong=await hass.config_entries.options.async_configure(opt["flow_id"],{
                "confirmed_timeout_s":0,"trial_cap_w":500,"verified_legacy":True,"register_feedback":readback,
            })
            assert wrong["errors"]["confirmed_timeout_s"]=="invalid_timeout",wrong
            good=await hass.config_entries.options.async_configure(opt["flow_id"],{
                "confirmed_timeout_s":20,"trial_cap_w":500,"verified_legacy":True,"register_feedback":readback,
            })
            assert good["type"] is FlowResultType.CREATE_ENTRY,good
            await hass.async_block_till_done()
            assert not writes
            await must_block("Altregler")
            for old in legacy:
                hass.states.async_set(old,"off",{"current":0})
            report(hass)
            hass.states.async_set(readback,"0",{"unit_of_measurement":"W"})
            await switch(True)
            assert hass.states.is_state(eid,"on")
            assert not writes
            c=entry.runtime_data
            target=registry.async_get_entity_id("sensor",DOMAIN,entry.entry_id+"_target")
            payload_stop={"entry_id":entry.entry_id}
            await hass.auth.async_create_user("Eigentümer")
            user=await hass.auth.async_create_user("Nur Lesen")
            assert not user.is_admin

            async def stop_as_user(service, data):
                await hass.services.async_call(DOMAIN,service,data,blocking=True,context=Context(user_id=user.id))

            def states(g,h):
                report(hass)
                hass.states.async_set(MEASURE["grid"],str(g),{"unit_of_measurement":"W"})
                hass.states.async_set(MEASURE["heater"],str(h),{"unit_of_measurement":"W"})
            h=0
            for t in range(0,43,3):
                states(h-900,h)
                with patch.object(co,"monotonic",return_value=c.start_time+t+1):
                    await c.async_refresh()
                h=writes[-1]
            assert h==500 and max(writes)==500, writes
            assert c.data.mode=="active" and c.data.sent_w==500, c.data
            count=len(writes)
            try:
                await stop_as_user("stop_control",payload_stop)
            except Unauthorized:
                pass
            else:
                raise AssertionError("stop_control unexpectedly allowed for non-admin")
            assert len(writes)==count and c.live.active
            with patch.object(co,"monotonic",return_value=c.start_time+44):
                await hass.services.async_call(DOMAIN,"stop_control",payload_stop,blocking=True)
            assert writes[-1]==0 and c.live.stop_status=="pending"
            states(h-900,h)  # Actual measurement still 500 W despite register acknowledgment.
            with patch.object(co,"monotonic",return_value=c.start_time+45):
                await c.async_refresh()
            assert hass.states.is_state(eid,"off") and c.data.stop_status=="confirmed"
            assert hass.states.get(target).attributes["stop_status"]=="confirmed"
            assert hass.states.get(MEASURE["heater"]).state=="500"
            n=len(writes)
            assert await hass.config_entries.async_reload(entry.entry_id)
            await hass.async_block_till_done()
            assert hass.states.is_state(eid,"off") and len(writes)==n,writes
            c=entry.runtime_data
            # Use an integer epoch for exact simulated countdown samples.
            c.start_time=int(c.start_time)
            target=registry.async_get_entity_id("sensor",DOMAIN,entry.entry_id+"_target")
            payload={"entry_id":entry.entry_id,"power_w":250,"duration_min":1}
            report(hass)
            hass.states.async_set(readback,"0",{"unit_of_measurement":"W"})
            try:
                await stop_as_user("manual_start",payload)
            except Unauthorized:
                pass
            else:
                raise AssertionError("manual control unexpectedly allowed for non-admin")
            assert len(writes)==n
            with patch.object(co,"monotonic",return_value=c.start_time+1):
                await hass.services.async_call(DOMAIN,"manual_start",payload,blocking=True)
            assert len(writes)==n and c.live.manual_until==61
            h=0
            for t in range(1,63,3):
                states(h-900,h)
                with patch.object(co,"monotonic",return_value=c.start_time+t):
                    await c.async_refresh()
                h=writes[-1]
                if t==58:
                    attrs=hass.states.get(target).attributes
                    assert attrs["mode"]=="manual" and attrs["manual_target_w"]==250
                    assert h==250 and attrs["manual_remaining_s"]==3, (h, attrs["manual_remaining_s"])
            assert writes[-1]==0 and max(writes[n:])==250
            assert not c.live.active and not c.live.fault
            assert hass.states.get(target).attributes["mode"]=="shadow"
            report(hass)
            hass.states.async_set(readback,"0",{"unit_of_measurement":"W"})
            with patch.object(co,"monotonic",return_value=c.start_time+62):
                await hass.services.async_call(DOMAIN,"manual_start",payload,blocking=True)
            await hass.services.async_call(DOMAIN,"manual_stop",{"entry_id":entry.entry_id},blocking=True)
            assert writes[-1]==0 and not c.live.active
            report(hass)
            hass.states.async_set(readback,"0",{"unit_of_measurement":"W"})
            with patch.object(co,"monotonic",return_value=c.start_time+64):
                await hass.services.async_call(DOMAIN,"manual_start",payload,blocking=True)
            assert c.live.manual_until==124
            with patch.object(co,"monotonic",return_value=c.start_time+65):
                await hass.services.async_call(DOMAIN,"stop_control",payload_stop,blocking=True)
            assert writes[-1]==0 and not c.live.active and c.live.manual_until is None
            n=len(writes)
            await hass.services.async_call(DOMAIN,"stop_control",payload_stop,blocking=True)
            assert len(writes)==n, writes
            print("HA Core",version("homeassistant"),": Optionen, 7 Altregler-Sperren, Vorschau ohne Writes, 500 W am simulierten Modbus, 0 W bei Aus, Reload ohne Wiederanlauf, Admin-Sperre, gemeinsames Aus aus beiden Betriebsarten, getrennte Null-Rückmeldung und manueller Timer: PASS")
        finally:
            await hass.async_stop()


if __name__=="__main__":
    asyncio.run(main())
