"""Explicit, non-restoring operating switch for the reviewed handover."""
from homeassistant.components.switch import SwitchEntity
from homeassistant.core import callback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .sensor import device_info


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([ElwaAutomatic(entry)])


class ElwaAutomatic(CoordinatorEntity, SwitchEntity):
    _attr_has_entity_name = True
    _attr_name = "Automatik"
    _attr_icon = "mdi:water-boiler-auto"

    def __init__(self, entry):
        super().__init__(entry.runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_automatic"
        self._attr_device_info = device_info(entry)
        self._state_seen = False

    @property
    def is_on(self):
        return self.coordinator.live.active

    async def async_turn_on(self, **kwargs):
        await self.coordinator.async_arm()
        self._state_seen = self.is_on
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        await self.coordinator.live.stop()
        self._state_seen = self.is_on
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self):
        if self._state_seen != self.is_on:
            self._state_seen = self.is_on
            self.async_write_ha_state()
