"""Home Assistant setup wizard and optional live handover configuration."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import device_registry, entity_registry
from homeassistant.helpers.selector import (
    BooleanSelector, EntitySelector, EntitySelectorConfig,
    NumberSelector, NumberSelectorConfig, NumberSelectorMode, ObjectSelector,
    SelectSelector, SelectSelectorConfig, SelectSelectorMode,
)
from homeassistant.util.dt import utcnow

from .coordinator import power_sample, soc_sample
from .model_config import (
    DAILY_ENERGY, DOMAIN, ENERGY_UNITS, PROFILES, PROFILE_DE,
    batteries, daily_energy_sources, normalise, settings_for,
)
from .ledger import CHANNELS, price_value
from .omni import PAIR_OPTION, InvalidPair, ac_candidates, store_pairs, suggested_pairs
from .regler import fresh

MEASURE = ("grid", "heater", "pv", "temperature", "ready", "grid_invert")
STORAGE = ("storage", "batt_charge_positive", "batt_discharge_positive",
           "soc_sources", "min_soc_pct", "battery_max_age_s")
TUNING = ("profile", "reserve_w", "start_export_w", "min_heat_w", "max_w")


def power_entities(multiple=False):
    return EntitySelector(EntitySelectorConfig(domain="sensor", multiple=multiple))


def numeric(lo, hi, unit):
    return NumberSelector(NumberSelectorConfig(
        min=lo, max=hi, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement=unit))


def measuring_schema():
    return vol.Schema({
        vol.Required("grid"): power_entities(),
        vol.Required("heater"): power_entities(),
        vol.Optional("pv"): power_entities(),
        vol.Optional("temperature"): power_entities(),
        vol.Optional("ready"): EntitySelector(EntitySelectorConfig(domain="binary_sensor")),
        vol.Optional("grid_invert", default=False): BooleanSelector(),
    })


def storage_schema():
    return vol.Schema({
        vol.Required("storage", default=True): BooleanSelector(),
        vol.Optional("batt_charge_positive"): power_entities(True),
        vol.Optional("batt_discharge_positive"): power_entities(True),
        vol.Optional("soc_sources"): power_entities(True),
        vol.Optional("min_soc_pct", default=0): numeric(0, 100, "%"),
        vol.Optional("battery_max_age_s", default=12): numeric(3, 60, "s"),
    })


def energy_schema():
    return vol.Schema({vol.Optional(key): power_entities() for key in DAILY_ENERGY})


def tuning_schema():
    return vol.Schema({
        vol.Required("profile", default="balanced"): SelectSelector(SelectSelectorConfig(
            options=list(PROFILES), translation_key="profile", mode=SelectSelectorMode.DROPDOWN)),
        vol.Optional("reserve_w", default=25): numeric(10, 250, "W"),
        vol.Optional("start_export_w", default=200): numeric(50, 1500, "W"),
        vol.Optional("min_heat_w", default=75): numeric(25, 600, "W"),
        vol.Optional("max_w", default=3500): numeric(50, 3500, "W"),
    })


class ElwaConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    # Existing setup data stays readable by normalise(), so no migration is needed.
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return ElwaOptions()

    def __init__(self):
        self.draft = {}
        self.reconfiguring = False

    def _set_section(self, keys, values):
        for k in keys:
            self.draft.pop(k, None)
            if k in values and values[k] not in (None, ""):
                self.draft[k] = values[k]

    def _form(self, step, builder, suggestion, errors=None, desc=None):
        return self.async_show_form(
            step_id=step, data_schema=self.add_suggested_values_to_schema(builder(), suggestion),
            errors=errors or {}, description_placeholders=desc,
        )

    def _sources_are_outputs(self, sources):
        registry = entity_registry.async_get(self.hass)
        return any((entity := registry.async_get(e)) is not None and entity.platform == DOMAIN for e in sources)

    async def async_step_user(self, user_input=None):
        await self.async_set_unique_id("elwa-shadow")
        self._abort_if_unique_id_configured()
        return await self._measure("user", user_input)

    async def async_step_reconfigure(self, user_input=None):
        if not self.reconfiguring:
            self.draft = normalise(self._get_reconfigure_entry().data)
            self.reconfiguring = True
        return await self._measure("reconfigure", user_input)

    async def _measure(self, step, user_input=None):
        errors = {}
        if user_input is not None:
            sources = [user_input[key] for key in ("grid", "heater", "pv", "temperature", "ready") if user_input.get(key)]
            if len(set(sources)) != len(sources):
                errors["base"] = "duplicate_sources"
            elif self._sources_are_outputs(sources):
                errors["base"] = "recursive_input"
            else:
                self._set_section(MEASURE, user_input)
                return await self.async_step_batteries()
        suggested = dict(user_input or self.draft)
        if not suggested:
            for field, eid in (("grid", "sensor.grid_power_fast"), ("heater", "sensor.elwa_power_shelly")):
                if self.hass.states.get(eid) is not None:
                    suggested[field] = eid
        return self._form(step, measuring_schema, suggested, errors)

    async def async_step_batteries(self, user_input=None):
        errors = {}
        if user_input is not None:
            raw = {**user_input}
            if not raw.get("storage"):
                raw.update(batt_charge_positive=[], batt_discharge_positive=[], soc_sources=[], min_soc_pct=0)
            powers = list(raw.get("batt_charge_positive") or []) + list(raw.get("batt_discharge_positive") or [])
            soc = list(raw.get("soc_sources") or [])
            prior = [self.draft[k] for k in ("grid","heater","pv","temperature","ready") if self.draft.get(k)]
            all_sources = prior + powers + soc
            if len(set(all_sources)) != len(all_sources):
                errors["base"] = "duplicate_sources"
            elif self._sources_are_outputs(powers + soc):
                errors["base"] = "recursive_input"
            elif raw.get("storage") and not powers:
                errors["base"] = "need_batt_power"
            elif len(powers) > 8 or len(soc) > 8:
                errors["base"] = "too_many_sources"
            elif float(raw.get("min_soc_pct",0)) > 0 and not soc:
                errors["base"] = "need_soc"
            else:
                self._set_section(STORAGE, raw)
                return await self.async_step_tuning()
        suggested = dict(user_input or self.draft)
        if not user_input and "storage" not in suggested:
            ids = ["sensor.batt_l1_power", "sensor.batt_l3_power"]
            suggested["batt_charge_positive"] = [eid for eid in ids if self.hass.states.get(eid) is not None]
        return self._form("batteries", storage_schema, suggested, errors)

    async def async_step_tuning(self, user_input=None):
        errors = {}
        if user_input is not None:
            cfg = normalise({**self.draft, **user_input})
            if cfg["profile"] not in PROFILES:
                errors["base"] = "invalid_profile"
            elif cfg["max_w"] < cfg["min_heat_w"]:
                errors["base"] = "invalid_limits"
            elif cfg["start_export_w"] < cfg["min_heat_w"] + cfg["reserve_w"]:
                errors["base"] = "low_start_threshold"
            else:
                self._set_section(TUNING, user_input)
                return await self.async_step_daily_energy()
        return self._form("tuning", tuning_schema, user_input or self.draft, errors)

    async def async_step_daily_energy(self, user_input=None):
        errors = {}
        if user_input is not None:
            selected = daily_energy_sources(user_input)
            ids = list(selected.values())
            other = {self.draft[k] for k in ("grid", "heater", "pv", "temperature", "ready")
                     if self.draft.get(k)}
            for key in ("batt_charge_positive", "batt_discharge_positive", "soc_sources"):
                other.update(self.draft.get(key) or [])
            if len(set(ids)) != len(ids) or set(ids) & other:
                errors["base"] = "duplicate_sources"
            elif self._sources_are_outputs(ids):
                errors["base"] = "recursive_input"
            else:
                for key, eid in selected.items():
                    state = self.hass.states.get(eid)
                    if state is None:
                        # Some integrations publish their first sensor state later.
                        continue
                    unit = state.attributes.get("unit_of_measurement")
                    if unit not in ENERGY_UNITS and (unit or state.state not in ("unknown", "unavailable")):
                        errors[key] = "need_energy_unit"
            if not errors:
                self._set_section(DAILY_ENERGY, selected)
                return await self.async_step_review()
        suggested = self.draft if user_input is None else user_input
        return self._form("daily_energy", energy_schema, suggested, errors)

    def _preview(self, cfg):
        now = utcnow()
        limits = settings_for(cfg)
        get = self.hass.states.get
        def value(key, age, bound, inv=False, kind=None):
            eid = cfg.get(key)
            if not eid:
                return "–"
            x = power_sample(get(eid), now, inv)
            lo = -5 if key in {"heater", "pv"} else -bound
            if not fresh(x, age, lo, bound):
                return eid + ": –"
            n = x.value
            suffix = (" · " + (("Bezug" if n>0 else "Einspeisung") if n else "ausgeglichen")
                      if kind=="grid" else "")
            return f"{eid}: {n:+.0f} W{suffix}" if kind=="grid" else f"{eid}: {n:.0f} W"
        bat = []
        for eid, inv in batteries(cfg):
            n = power_sample(get(eid), now, inv)
            if not fresh(n, limits.max_batt_age_s, -5000, 5000):
                bat.append(f"{eid}: –")
            else:
                bat.append(f"{eid}: {n.value:+.0f} W")
        soc = [soc_sample(get(eid), now) for eid in cfg["soc_sources"]]
        soc_min = f"{min(soc):.0f} %" if soc and all(x is not None for x in soc) else "–"
        return dict(grid=value("grid", limits.max_grid_age_s, 50000, cfg["grid_invert"], "grid"),
                    heater=value("heater", limits.max_elwa_age_s, 4000), pv=value("pv", 15, 50000),
                    batteries=" · ".join(bat) or "–", soc=soc_min,
                    profile=PROFILE_DE[cfg["profile"]], reserve=str(cfg["reserve_w"]),
                    start=str(cfg["start_export_w"]), daily_count=str(len(daily_energy_sources(cfg))))

    async def async_step_review(self, user_input=None):
        cfg = normalise(self.draft)
        errors = {}
        if user_input is not None:
            if not user_input.get("confirm"):
                errors["base"] = "need_confirmation"
            elif self.reconfiguring:
                return self.async_update_reload_and_abort(self._get_reconfigure_entry(), data=cfg)
            else:
                return self.async_create_entry(title="ELWA Überschuss (Vorschau)", data=cfg)
        return self._form("review", lambda: vol.Schema({
            vol.Required("confirm", default=False): BooleanSelector(),
        }), user_input or {}, errors, self._preview(cfg))


class ElwaOptions(config_entries.OptionsFlowWithReload):
    async def async_step_init(self, user_input=None):
        errors = {}
        sources = batteries(normalise(self.config_entry.data))
        entities = entity_registry.async_get(self.hass)
        devices = device_registry.async_get(self.hass)
        candidates = ac_candidates(entities, devices) if sources else []
        if user_input is not None:
            v = dict(user_input)
            if PAIR_OPTION in v:
                try:
                    v[PAIR_OPTION] = store_pairs(entities, devices, sources, v[PAIR_OPTION])
                except InvalidPair:
                    errors[PAIR_OPTION] = "invalid_omni_pair"
            elif PAIR_OPTION in self.config_entry.options:
                # An omitted optional field is not an explicit clear ([]).
                v[PAIR_OPTION] = self.config_entry.options[PAIR_OPTION]
            if v.get("verified_legacy"):
                feedback = v.get("register_feedback")
                rec = entity_registry.async_get(self.hass).async_get(feedback) if feedback else None
                if rec is None or rec.platform != "modbus" or rec.unique_id != "elwa_modbus_leistungsvorgabe":
                    errors["register_feedback"] = "invalid_feedback"
                if not 10 <= v.get("confirmed_timeout_s", 0) <= 30:
                    errors["confirmed_timeout_s"] = "invalid_timeout"
                if not 100 <= v.get("trial_cap_w", 0) <= 3500:
                    errors["trial_cap_w"] = "invalid_trial_cap"
            if v.get("archive_enabled"):
                prefix = "meter_"
                sources = {key: v[prefix + key] for key in CHANNELS if v.get(prefix + key)}
                if not sources:
                    errors["archive_enabled"] = "missing_archive_meters"
                if len(sources) != len(set(sources.values())):
                    errors["archive_enabled"] = "duplicate_sources"
                if set(sources.values()) & set(daily_energy_sources(self.config_entry.data).values()):
                    errors["archive_enabled"] = "daily_is_not_total"
                for key, eid in sources.items():
                    state = self.hass.states.get(eid)
                    if state and state.attributes.get("unit_of_measurement") not in ENERGY_UNITS and state.state not in ("unknown", "unavailable"):
                        errors[prefix + key] = "need_energy_unit"
                if eid := v.get("price_source"):
                    p = self.hass.states.get(eid)
                    unit = p.attributes.get("unit_of_measurement") if p else None
                    if unit and price_value(0, unit) is None:
                        errors["price_source"] = "price_unit_unsupported"
            if not errors:
                return self.async_create_entry(title="", data=v)
        suggestion = dict(self.config_entry.options if user_input is None else user_input)
        if not suggestion.get("register_feedback"):
            reg = entity_registry.async_get(self.hass)
            eid = reg.async_get_entity_id("sensor", "modbus", "elwa_modbus_leistungsvorgabe")
            if eid:
                suggestion["register_feedback"] = eid
        default_meters = dict(import_="sensor.grid_import_energie_aus_leistung",
              export="sensor.grid_export_energie_aus_leistung", pv="sensor.pv_energie_aus_leistung",
              heater="sensor.elwa_energie_aus_leistung", house="sensor.home_energie_aus_leistung",
              battery_charge="sensor.batterie_lade_energie_aus_leistung",
              battery_discharge="sensor.batterie_entlade_energie_aus_leistung")
        if user_input is None and not self.config_entry.options.get("archive_enabled"):
            for key, e in default_meters.items():
                option = "meter_" + key.rstrip("_")
                if not suggestion.get(option) and self.hass.states.get(e) is not None:
                    suggestion[option] = e
            p = "input_number.electricity_price_eur_kwh"
            if not suggestion.get("price_source") and self.hass.states.get(p) is not None:
                suggestion["price_source"] = p
        if user_input is None:
            suggestion[PAIR_OPTION] = suggested_pairs(
                entities, devices, sources, self.config_entry.options.get(PAIR_OPTION, ()))
        pairing = {}
        if candidates:
            pairing[vol.Optional(PAIR_OPTION)] = ObjectSelector({
                "multiple": True,
                "label_field": "power_source",
                "description_field": "omni_ac_power",
                "fields": {
                    "power_source": {
                        "label": "ELWA · Leistungssensor",
                        "required": True,
                        "selector": EntitySelector(EntitySelectorConfig(
                            domain="sensor", include_entities=[eid for eid, _ in sources])),
                    },
                    "omni_ac_power": {
                        "label": "OmniBattery · AC Power",
                        "required": True,
                        "selector": EntitySelector(EntitySelectorConfig(
                            domain="sensor", include_entities=candidates)),
                    },
                },
            })
        schema = vol.Schema({
            **pairing,
            vol.Optional("archive_enabled", default=False): BooleanSelector(),
            **{vol.Optional("meter_" + k): power_entities() for k in CHANNELS},
            vol.Optional("price_source"): EntitySelector(EntitySelectorConfig(domain=["sensor","input_number"])),
            vol.Optional("price_fallback_unit", default="EUR/kWh"): SelectSelector(SelectSelectorConfig(
                options=["EUR/kWh","ct/kWh"], mode=SelectSelectorMode.DROPDOWN)),
            vol.Optional("register_feedback"): power_entities(),
            vol.Optional("confirmed_timeout_s", default=0): numeric(0, 30, "s"),
            vol.Optional("trial_cap_w", default=500): numeric(100, 3500, "W"),
            vol.Optional("verified_legacy", default=False): BooleanSelector(),
        })
        return self.async_show_form(step_id="init", errors=errors,
              data_schema=self.add_suggested_values_to_schema(schema, suggestion))
