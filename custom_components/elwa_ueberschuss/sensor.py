"""Sensors for the ELWA dashboard."""
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfPower
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .active import MANUAL_MAX_MIN
from .model_config import PROFILE_DE, daily_energy_sources

DOMAIN = "elwa_ueberschuss"


def device_info(entry):
    # Keep the existing name/unique ids so dashboards survive the upgrade.
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)}, name="ELWA Überschuss Vorschau",
        manufacturer="Lokale Berechnung", model="PV-Überschussregler",
    )


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(ElwaSensor(entry, key, label) for key, label in (
        ("target", "Sollleistung"), ("budget", "PV-Heizbudget"), ("status", "Regelstatus"),
    ))


class ElwaSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, entry, key, label):
        super().__init__(entry.runtime_data)
        self.key = key
        self._attr_name = label
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = device_info(entry)
        if key != "status":
            self._attr_device_class = SensorDeviceClass.POWER
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_native_unit_of_measurement = UnitOfPower.WATT
        self._attr_icon = "mdi:water-boiler" if key != "status" else "mdi:information-outline"

    @property
    def native_value(self):
        data = self.coordinator.data
        return {"target": data.watts, "budget": data.budget_w, "status": data.status}[self.key]

    @property
    def extra_state_attributes(self):
        cfg = self.coordinator.config
        if self.key != "target":
            return None
        return {
            "mode": self.coordinator.data.mode,
            "fault": self.coordinator.data.fault,
            "stop_status": self.coordinator.data.stop_status,
            "house_power_w": self.coordinator.data.house_power_w,
            "manual_entry_id": self.coordinator.config_entry.entry_id,
            "manual_available": self.coordinator.data.manual_available,
            "manual_min_w": self.coordinator.live.manual_min,
            "manual_cap_w": self.coordinator.live.settings.max_w,
            "manual_max_min": MANUAL_MAX_MIN,
            "manual_remaining_s": self.coordinator.data.manual_remaining_s,
            "manual_target_w": self.coordinator.data.manual_target_w,
            "sent_w": self.coordinator.data.sent_w,
            "reason": self.coordinator.data.status,
            "data_valid": self.coordinator.data.valid,
            "reserve_w": int(cfg.get("reserve_w", 25)),
            "start_export_w": int(cfg.get("start_export_w", 200)),
            "grid_sensor": cfg["grid"],
            "heater_sensor": cfg["heater"],
            "battery_sources": self.coordinator.source_details,
            "storage": bool(cfg["storage"]),
            "battery_max_age_s": float(cfg["battery_max_age_s"]),
            "soc_min_pct": self.coordinator.data.soc_min_pct,
            "profile": PROFILE_DE[cfg["profile"]],
            "temperature_sensor": cfg.get("temperature"),
            "daily_energy_sources": daily_energy_sources(cfg),
            "pv_sensor": cfg.get("pv"),
            "ready_sensor": cfg.get("ready"),
            "grid_inverted": cfg.get("grid_invert", False),
            "max_heat_w": int(cfg["max_w"]),
        }
