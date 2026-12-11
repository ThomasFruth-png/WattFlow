"""Portable defaults and old-entry compatibility."""
from .regler import Settings

DOMAIN = "elwa_ueberschuss"
DAILY_ENERGY = (
    "energy_import", "energy_export", "energy_heater", "energy_pv", "energy_house",
    "energy_battery_charge", "energy_battery_discharge",
)
ENERGY_UNITS = ("Wh", "kWh", "MWh")


def daily_energy_sources(cfg):
    """Report source IDs; never infer or total energy from power readings."""
    return {key: cfg[key] for key in DAILY_ENERGY if cfg.get(key)}
PROFILES = {
    "smooth": {"rise_w_s": 80, "confirm_rise_s": 4, "recovery_after_drop_s": 6},
    "balanced": {},
    "fast": {"rise_w_s": 180, "confirm_rise_s": 3, "recovery_after_drop_s": 3},
}
PROFILE_DE = {"smooth": "Ruhig", "balanced": "Ausgewogen", "fast": "Schnell"}


def normalise(data):
    cfg = dict(data)
    for k, v in {"profile": "balanced", "reserve_w": 25, "start_export_w": 200,
                 "min_heat_w": 75, "max_w": 3500, "battery_max_age_s": 12,
                 "min_soc_pct": 0, "grid_invert": False}.items():
        cfg.setdefault(k, v)
    if "storage" not in cfg:
        old = [cfg[k] for k in ("battery_1", "battery_3") if cfg.get(k)]
        cfg["storage"] = bool(old)
        cfg["batt_charge_positive"] = [] if cfg.get("battery_invert") else old
        cfg["batt_discharge_positive"] = old if cfg.get("battery_invert") else []
    for k in ("batt_charge_positive", "batt_discharge_positive", "soc_sources"):
        cfg[k] = list(cfg.get(k) or []) if cfg["storage"] else []
    if not cfg["storage"]:
        cfg["min_soc_pct"] = 0
    for key in ("battery_1", "battery_3", "battery_invert"):
        cfg.pop(key, None)
    return cfg


def batteries(cfg):
    """IDs and polarity (- means this source needs inversion)."""
    return [(e, False) for e in cfg["batt_charge_positive"]] + [
        (e, True) for e in cfg["batt_discharge_positive"]]


def settings_for(cfg):
    profile = PROFILES.get(cfg["profile"], {})
    return Settings(reserve_w=int(cfg["reserve_w"]), start_export_w=int(cfg["start_export_w"]),
                    min_heat_w=int(cfg["min_heat_w"]), max_w=int(cfg["max_w"]),
                    max_batt_age_s=float(cfg["battery_max_age_s"]), **profile)
