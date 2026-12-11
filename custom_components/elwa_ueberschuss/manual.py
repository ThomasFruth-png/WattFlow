"""Admin-only controls; delegate to the single guarded writer."""
import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.service import async_register_admin_service

from .active import MANUAL_MAX_MIN

DOMAIN = "elwa_ueberschuss"

START = vol.Schema({
    vol.Required("entry_id"): str,
    vol.Required("power_w"): vol.All(int, vol.Range(min=100, max=3500)),
    vol.Required("duration_min"): vol.All(int, vol.Range(min=1, max=MANUAL_MAX_MIN)),
})
STOP = vol.Schema({vol.Required("entry_id"): str})


def register_manual_services(hass):
    def coordinator(entry_id):
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
            raise HomeAssistantError("Diese ELWA-Integration ist nicht geladen.")
        return entry.runtime_data

    async def start(call):
        src = coordinator(call.data["entry_id"])
        await src.async_start_manual(call.data["power_w"], call.data["duration_min"])

    async def stop(call):
        await coordinator(call.data["entry_id"]).live.stop_manual()

    async def stop_control(call):
        await coordinator(call.data["entry_id"]).live.stop()

    async_register_admin_service(hass, DOMAIN, "stop_control", stop_control, STOP)
    async_register_admin_service(hass, DOMAIN, "manual_start", start, START)
    async_register_admin_service(hass, DOMAIN, "manual_stop", stop, STOP)
