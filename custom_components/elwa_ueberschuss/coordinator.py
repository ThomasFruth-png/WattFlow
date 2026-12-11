"""Read HA measurements for preview and the explicitly armed controller."""
import asyncio
from dataclasses import dataclass, replace
from datetime import timedelta
import logging
from math import ceil, floor, isfinite
from time import monotonic

from homeassistant.core import callback
from homeassistant.helpers import device_registry, entity_registry
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util.dt import utcnow

from .active import HUB, REGISTER, SLAVE, LiveWriter, legacy_clear, verified_setup
from .omni import PAIR_OPTION, PLATFORM as OMNI_PLATFORM, associations, telemetry
from .model_config import batteries, normalise, settings_for
from .regler import Controller, Inputs, Sample, fresh

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Snapshot:
    watts: int
    budget_w: int | None
    status: str
    valid: bool
    soc_min_pct: int | None = None
    mode: str = "shadow"
    sent_w: int | None = None
    manual_available: bool = False
    manual_remaining_s: int | None = None
    manual_target_w: int | None = None
    fault: bool = False
    stop_status: str | None = None
    house_power_w: int | None = None


def power_sample(state, now, invert=False):
    """Use report age; last_changed would make genuine steady readings stale."""
    if state is None or state.attributes.get("restored"):
        return Sample(None, float("inf"))
    timestamp = getattr(state, "last_reported", None)
    if timestamp is None:
        return Sample(None, float("inf"))
    age = (now - timestamp).total_seconds()
    if state.attributes.get("unit_of_measurement") not in {"W", "kW"}:
        return Sample(None, age)
    try:
        watts = float(state.state)
    except (ValueError, TypeError):
        return Sample(None, age)
    scale = 1000 if state.attributes["unit_of_measurement"] == "kW" else 1
    return Sample(watts * scale * (-1 if invert else 1), age)


def house_power_w(pv, inputs, settings, storage_sources_known):
    """Estimate non-ELWA house load from real AC powers, not the simulated target."""
    if not storage_sources_known:
        return None
    samples = (
        (pv, 15, -5, 50000),
        (inputs.grid, settings.max_grid_age_s, -50000, 50000),
        (inputs.heater, settings.max_elwa_age_s, -5, 4000),
        *((r, settings.max_batt_age_s, -5000, 5000) for r in inputs.battery_samples),
    )
    if not all(fresh(*sample) for sample in samples):
        return None
    # Positive grid = import; positive battery = charging. Readings are not
    # perfectly synchronous; never manufacture a load from a negative residual.
    load = (max(0, pv.value) + inputs.grid.value - max(0, inputs.heater.value)
            - sum(r.value for r in inputs.battery_samples))
    return round(load) if load >= 0 else None


def soc_sample(state, now):
    if (state is None or state.attributes.get("restored")
            or state.attributes.get("unit_of_measurement") != "%"):
        return None
    timestamp = getattr(state, "last_reported", None)
    if timestamp is None or not 0 <= (now - timestamp).total_seconds() <= 900:
        return None
    try:
        pct = float(state.state)
    except (ValueError, TypeError):
        return None
    return pct if isfinite(pct) and 0 <= pct <= 100 else None


class Shadow:
    def __init__(self, settings):
        self.core = Controller(settings)
        self.virtual_w = 0

    def step(self, t, x):
        c = self.core.c
        is_valid = (
            fresh(x.grid, c.max_grid_age_s, -50000, 50000)
            and fresh(x.heater, c.max_elwa_age_s, -5, 4000)
            and all(fresh(b, c.max_batt_age_s, -5000, 5000) for b in x.battery_samples)
            and x.ready is not None
        )
        if not is_valid:
            result = self.core.update(t, x)
            self.virtual_w = 0
            return Snapshot(0, None, result.reason, False)
        assert x.heater.value is not None and x.grid.value is not None
        assert all(b.value is not None for b in x.battery_samples)
        # The old HA automation still changes the real heater. Derive a
        # counterfactual grid reading with its measured heater draw removed
        # and our last virtual draw put back. Battery behaviour stays observed.
        measured_heat = max(0, x.heater.value)
        battery_out = sum(max(0, -b.value) for b in x.battery_samples if b.value is not None)
        net_without_real_heater = x.grid.value - measured_heat
        near_pair = abs(x.grid.age_s - x.heater.age_s) <= c.max_up_skew_s
        if x.ready is False:
            budget = 0
        else:
            budget = floor(max(0, min(c.max_w, -net_without_real_heater - battery_out - c.reserve_w))) if near_pair else None
        shadow_input = replace(
            x, grid=Sample(net_without_real_heater + self.virtual_w, x.grid.age_s),
            heater=Sample(self.virtual_w, x.heater.age_s),
        )
        result = self.core.update(t, shadow_input)
        self.virtual_w = result.watts
        return Snapshot(result.watts, budget, result.reason, True)


def battery_source_details(hass, config, sources, omni_pairs=()):
    """Expose optional per-battery registry-backed display data."""
    entities = entity_registry.async_get(hass)
    devices = device_registry.async_get(hass)
    matches = associations(entities, devices, sources, omni_pairs)
    soc_by_device = {}
    for eid in config["soc_sources"]:
        ent = entities.async_get(eid)
        if ent is not None and ent.device_id:
            soc_by_device.setdefault(ent.device_id, []).append(eid)
    out = []
    for eid, inv in sources:
        detail = {"entity": eid, "inverted": inv}
        ent = entities.async_get(eid)
        if ent is not None and ent.device_id:
            soc = soc_by_device.get(ent.device_id, [])
            if len(soc) == 1:
                detail["soc_entity"] = soc[0]
            dev = devices.async_get(ent.device_id)
            if dev is not None and (label := dev.name_by_user or dev.name):
                detail["label"] = label
        if (omni_device := matches.get(eid)) is not None:
            dev = devices.async_get(omni_device)
            if data := telemetry(entities, dev, omni_device):
                detail["omni"] = data
            if dev is not None and (label := dev.name_by_user or dev.name):
                detail["label"] = label
        out.append(detail)
    return out


class ShadowCoordinator(DataUpdateCoordinator[Snapshot]):
    def __init__(self, hass, entry):
        super().__init__(hass, _LOGGER, config_entry=entry, name="ELWA Überschuss (Vorschau)",
                         update_interval=timedelta(seconds=1), always_update=False)
        self.config = normalise(entry.data)
        self.sources = batteries(self.config)
        self.shadow = Shadow(settings_for(self.config))
        self.start_time = monotonic()
        opts = self.options = dict(entry.options)
        self.source_details = battery_source_details(hass, self.config, self.sources, opts.get(PAIR_OPTION, ()))
        for event_type in (entity_registry.EVENT_ENTITY_REGISTRY_UPDATED, device_registry.EVENT_DEVICE_REGISTRY_UPDATED):
            entry.async_on_unload(hass.bus.async_listen(event_type, self._source_registry_changed))
        cap = int(opts.get("trial_cap_w", 500))
        self.live = LiveWriter(
            settings_for(self.config), self._send_w,
            lambda: legacy_clear(self.hass),
            lambda: (self.config["storage"] and len(self.sources) >= 2
                     and cap >= settings_for(self.config).min_heat_w
                     and verified_setup(self.hass, opts)),
            cap,
            clock=lambda: monotonic() - self.start_time,
        )
        self.live_status = "Automatik wartet auf Messwerte"

    @callback
    def _source_registry_changed(self, event):
        # Re-evaluate only on relevant registry changes, not on telemetry updates.
        if not self.sources:
            return
        if event.event_type == entity_registry.EVENT_ENTITY_REGISTRY_UPDATED:
            eid = event.data.get("entity_id")
            previous = event.data.get("old_entity_id")
            known = {eid for eid, _ in self.sources} | set(self.config["soc_sources"])
            known.update(eid for row in self.source_details for eid in row.get("omni", {}).values())
            item = entity_registry.async_get(self.hass).async_get(eid) if eid else None
            if eid not in known and previous not in known and getattr(item, "platform", None) != OMNI_PLATFORM:
                return
        details = battery_source_details(self.hass, self.config, self.sources, self.options.get(PAIR_OPTION, ()))
        if details != self.source_details:
            self.source_details = details
            if self.data is not None:
                self.async_update_listeners()

    async def _send_w(self, value):
        async with asyncio.timeout(7):
            await self.hass.services.async_call(
                "modbus", "write_register",
                {"hub": HUB, "slave": SLAVE, "address": REGISTER, "value": value},
                blocking=True,
            )

    async def async_arm(self):
        x, echo, _, _ = self._inputs()
        await self.live.arm(x, echo)
        self.live_status = "Automatik wartet auf stabilen PV-Überschuss"

    async def async_start_manual(self, power_w, duration_min):
        x, echo, _, _ = self._inputs()
        await self.live.start_manual(monotonic() - self.start_time, x, echo, power_w, duration_min)
        self.live_status = "Manuell wartet auf stabilen PV-Überschuss"

    def _inputs(self):

        now = utcnow()
        cfg = self.config
        get = self.hass.states.get
        ready_id = cfg.get("ready")
        ready_state = get(ready_id) if ready_id else None
        if ready_id:
            ready = {"on": True, "off": False}.get(ready_state.state) if ready_state is not None else None
            if ready_state is not None and ready_state.attributes.get("restored"):
                ready = None
        else:
            ready = True  # no optional source gating; live still requires explicit arming
        soc_values = [soc_sample(get(ent), now) for ent in cfg["soc_sources"]]
        soc_min = min(soc_values) if soc_values and all(x is not None for x in soc_values) else None
        threshold = cfg["min_soc_pct"]
        gate_reason = None
        if ready is True and threshold > 0:
            if soc_min is None:
                ready = None
                gate_reason = "Akkufreigabe fehlt: Ladezustand nicht aktuell"
            elif soc_min < threshold:
                ready = False
                gate_reason = f"Akkuvorrang: Mindest-SOC {threshold:g} % noch nicht erreicht"
        bat = [power_sample(get(ent), now, inv) for ent, inv in self.sources]
        bat += [Sample(0, 0)] * max(0, 2 - len(bat))
        x = Inputs(
            power_sample(get(cfg["grid"]), now, cfg.get("grid_invert", False)),
            power_sample(get(cfg["heater"]), now), bat[0], bat[1], ready, tuple(bat[2:]),
        )
        echo_id = self.options.get("register_feedback")
        echo = power_sample(get(echo_id) if echo_id else None, now)
        return x, echo, gate_reason, (int(soc_min) if soc_min is not None else None)

    async def _async_update_data(self):
        t = monotonic() - self.start_time
        x, echo, gate_reason, soc_min = self._inputs()
        cfg = self.config
        pv = power_sample(self.hass.states.get(cfg["pv"]) if cfg.get("pv") else None, utcnow())
        house = house_power_w(pv, x, self.shadow.core.c, not cfg["storage"] or bool(self.sources))
        result = self.shadow.step(t, x)
        if gate_reason and result.status.startswith("PV-Heizen nicht freigegeben"):
            result = replace(result, status=gate_reason)
        active = await self.live.tick(t, x, echo)
        if self.live.active:
            if active is not None:
                self.live_status = gate_reason or active.reason
            sent = self.live.last_sent
            remaining = None if self.live.manual_until is None else max(0, ceil(self.live.manual_until - t))
            result = Snapshot(sent or 0, result.budget_w, self.live_status, True,
                              mode="active" if remaining is None else "manual", sent_w=sent,
                              manual_remaining_s=remaining, manual_target_w=self.live.manual_target)
        elif self.live.reason:
            result = replace(result, status=self.live.reason + " | " + result.status)
        manual_available = (self.live.can_arm() and self.live.ownership()
                            and self.live.settings.max_w >= self.live.manual_min)
        return replace(result, soc_min_pct=soc_min, manual_available=manual_available,
                       fault=self.live.fault, house_power_w=house, stop_status=self.live.stop_status)
