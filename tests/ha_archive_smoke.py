"""HA configuration, live state listeners, disk persistence and admin archive reads."""
import asyncio
from datetime import datetime, timedelta, timezone
from importlib.metadata import version
from pathlib import Path
import tempfile
import shutil
import sys
from types import SimpleNamespace
from unittest.mock import patch

from homeassistant import bootstrap, loader
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import Unauthorized

from ha_smoke import MEASURE, BATTERIES, TUNING, submit, report

DOMAIN="elwa_ueberschuss"
P="input_number.test_tariff"
E="sensor.test_grid_energy_total"


async def main():
    source=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="elwa-archive-test-") as work:
        root=Path(work)
        shutil.copytree(source/"custom_components",root/"custom_components")
        sys.path.insert(0,str(root))
        hass=HomeAssistant(work)
        loader.async_setup(hass)
        try:
            assert await bootstrap.async_from_config_dict({"homeassistant":{"time_zone":"Europe/Berlin"}},hass) is not None
            await hass.async_start()
            report(hass)
            flow=await hass.config_entries.flow.async_init(DOMAIN,context={"source":SOURCE_USER})
            for vals in (MEASURE,BATTERIES,TUNING,{},{"confirm":True}):
                flow=await submit(hass, flow, vals)
            await hass.async_block_till_done()
            assert flow["type"] is FlowResultType.CREATE_ENTRY,flow
            entry=flow["result"]
            from custom_components.elwa_ueberschuss import energy_archive as ea
            now=datetime(2026,12,11,7,0,tzinfo=timezone.utc)
            rate=28
            count=400
            def states():
                hass.states.async_set(E,str(count),{"unit_of_measurement":"kWh"},timestamp=now.timestamp())
                hass.states.async_set(P,str(rate),{"unit_of_measurement":"ct/kWh"},timestamp=now.timestamp())
            with patch.object(ea,"utcnow",side_effect=lambda:now):
                states()
                opt=await hass.config_entries.options.async_init(entry.entry_id)
                wrong=await hass.config_entries.options.async_configure(opt["flow_id"],{
                    "archive_enabled":True,"meter_import":E,"meter_export":E,
                })
                assert wrong["errors"]["archive_enabled"]=="duplicate_sources",wrong
                opt=await hass.config_entries.options.async_configure(opt["flow_id"],{
                    "archive_enabled":True,"meter_import":E,"price_source":P,
                })
                assert opt["type"] is FlowResultType.CREATE_ENTRY,opt
                await hass.async_block_till_done()
                a=hass.data[ea.ARCHIVES_KEY][entry.entry_id]
                assert a.view(None)["days"]==[]
                now += timedelta(minutes=10);count += 1
                states();await hass.async_block_till_done()
                assert abs(a.view(2026)["days"][0]["cost"]-.28)<1e-8
                rate=33
                states();await hass.async_block_till_done()
                assert abs(a.view(2026)["days"][0]["cost"]-.28)<1e-8
                now+=timedelta(minutes=10);count+=1
                states();await hass.async_block_till_done()
                assert abs(a.view(2026)["days"][0]["cost"]-.61)<1e-8
                await a.flush()
                h=hass.data["websocket_api"][DOMAIN+"/archive"][0]
                results=[]
                conn=SimpleNamespace(user=SimpleNamespace(is_admin=False),
                                     send_result=lambda _,value:results.append(value))
                try:
                    h(hass,conn,{"id":1,"year":2026})
                except Unauthorized:
                    pass
                else:
                    raise AssertionError("archive must require admin")
                conn.user.is_admin=True
                h(hass,conn,{"id":2,"year":2026})
                assert abs(results[-1]["days"][0]["cost"]-.61)<1e-8
                assert await hass.config_entries.async_reload(entry.entry_id)
                await hass.async_block_till_done()
                b=hass.data[ea.ARCHIVES_KEY][entry.entry_id]
                assert abs(b.view(2026)["days"][0]["cost"]-.61)<1e-8
                assert not entry.runtime_data.live.active
                assert (root/".storage"/f"{DOMAIN}.archive.{entry.entry_id}").is_file()
            print("HA Core",version("homeassistant"),": 28→33 ct, alter Betrag stabil, zwei kWh = 0,61 €, Admin-WS, Archiv nach Reload, kein Aktor: PASS")
        finally:
            await hass.async_stop()

if __name__=="__main__":
    asyncio.run(main())
