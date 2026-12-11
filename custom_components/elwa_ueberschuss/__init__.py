"""ELWA Überschuss: preview by default, optionally one guarded writer."""
from homeassistant.components import websocket_api
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform

from .coordinator import ShadowCoordinator
from .energy_archive import ARCHIVES_KEY, EnergyArchive, async_read_archive
from .manual import register_manual_services

PLATFORMS = [Platform.SENSOR, Platform.SWITCH]


async def async_setup(hass, config):
    hass.data.setdefault(ARCHIVES_KEY, {})
    websocket_api.async_register_command(hass, async_read_archive)
    register_manual_services(hass)
    return True


async def async_setup_entry(hass, entry):
    coordinator = ShadowCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    archive = EnergyArchive(hass, entry)
    await archive.start()
    hass.data[ARCHIVES_KEY][entry.entry_id] = archive

    async def stop(event):
        await coordinator.live.stop("Home Assistant wird beendet – Automatik aus")
        await archive.stop()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    await entry.runtime_data.live.stop("Integration wird entladen – Automatik aus")
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    if archive := hass.data[ARCHIVES_KEY].pop(entry.entry_id, None):
        await archive.stop()
    return True
