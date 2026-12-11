"""Independent, local energy archive. Does not read/write the heater actuator."""
from copy import deepcopy
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import asyncio
import logging

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util.dt import utcnow

from .ledger import CHANNELS, Ledger, energy_value, price_value
from .model_config import DOMAIN

_LOGGER = logging.getLogger(__name__)
ARCHIVES_KEY = f"{DOMAIN}_archives"


class EnergyArchive:
    def __init__(self, hass, entry):
        self.hass = hass
        self.options = dict(entry.options)
        self.sources = {key: self.options["meter_" + key] for key in CHANNELS
                        if self.options.get("meter_" + key)}
        self.price_id = self.options.get("price_source")
        self.enabled = bool(self.options.get("archive_enabled") and self.sources)
        self.zone = ZoneInfo(hass.config.time_zone or "UTC")
        self.store = Store(hass, 1, f"{DOMAIN}.archive.{entry.entry_id}", atomic_writes=True)
        self.ledger = Ledger(self.zone)
        self.dirty = False
        self.flush_lock = asyncio.Lock()
        self.listeners = []

    async def start(self):
        try:
            self.ledger = Ledger(self.zone, await self.store.async_load())
        except Exception as e:
            self.enabled = False
            _LOGGER.warning("ELWA-Archiv nicht geladen; keine Daten werden überschrieben: %s", type(e).__name__)
        if not self.enabled:
            return
        seen = set(self.sources.values())
        if self.price_id:
            seen.add(self.price_id)
        self.listeners.append(async_track_state_change_event(self.hass, seen, self.sample))
        self.listeners.append(async_track_time_interval(self.hass, self.flush, timedelta(seconds=60)))
        self.sample()

    @callback
    def sample(self, _=None):
        if not self.enabled:
            return
        now = utcnow().timestamp()
        get = self.hass.states.get
        p = get(self.price_id) if self.price_id else None
        rate = None
        if p is not None and not p.attributes.get("restored"):
            unit = p.attributes.get("unit_of_measurement")
            if not unit:
                unit = self.options.get("price_fallback_unit", "EUR/kWh")
            rate = price_value(p.state, unit)
        self.ledger.observe_price(now, rate)
        for key, eid in self.sources.items():
            state = get(eid)
            if state is None or state.attributes.get("restored"):
                continue
            # A real meter report is the anchor; a UI reload is not a measurement.
            ts = state.last_reported.timestamp()
            if now - ts > 1800 or ts > now + 1:
                continue
            value = energy_value(state.state, state.attributes.get("unit_of_measurement"))
            if self.ledger.observe_meter(key, eid, ts, value):
                self.dirty = True

    async def flush(self, _=None):
        async with self.flush_lock:
            self.sample()
            if self.dirty:
                snap = deepcopy(self.ledger.snapshot())
                self.dirty = False
                try:
                    await self.store.async_save(snap)
                except Exception:
                    self.dirty = True
                    _LOGGER.warning("ELWA-Archiv konnte nicht gespeichert werden; nächster Versuch folgt")

    async def stop(self):
        for close in self.listeners:
            close()
        self.listeners.clear()
        if self.enabled:
            await self.flush()

    def view(self, year):
        today = utcnow().astimezone(self.zone).date().isoformat()
        year = year or int(today[:4])
        data = self.ledger.days
        return {
            "days": [{"day": key, **data[key]} for key in sorted(data) if key[:4] == str(year)],
            "today": today, "years": sorted({int(k[:4]) for k in data} | {int(today[:4])}, reverse=True),
            "enabled": self.enabled, "sources": list(self.sources), "rate": self.ledger.rate,
            "started": (datetime.fromtimestamp(self.ledger.started, self.zone).isoformat()
                        if self.ledger.started is not None else None),
            "has_price_source": bool(self.price_id), "year": year,
        }


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/archive",
    vol.Optional("year"): vol.All(int, vol.Range(min=2000, max=2199)),
})
@websocket_api.require_admin
@callback
def async_read_archive(hass, connection, msg):
    archives = hass.data.get(ARCHIVES_KEY, {})
    if not archives:
        connection.send_error(msg["id"], "not_loaded", "ELWA-Integration nicht geladen")
        return
    archive = next(iter(archives.values()))
    connection.send_result(msg["id"], archive.view(msg.get("year")))
