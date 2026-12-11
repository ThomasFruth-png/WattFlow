"""Resolve read-only Omnibattery telemetry through Home Assistant's registries."""
from collections import Counter

from homeassistant.helpers import entity_registry

PLATFORM = "omnibattery"
PAIR_OPTION = "omni_pairs"
METRICS = (
    "battery_soc", "ac_power", "battery_status", "operating_mode",
    "internal_temperature", "stored_energy", "battery_total_energy",
    "total_daily_charging_energy", "total_daily_discharging_energy",
    "battery_voltage", "min_cell_voltage", "max_cell_voltage", "battery_soh",
    "battery_cycle_count", "battery_cycle_count_calc", "alarm_status",
    "battery_manual_mode",
)
SYSTEM_IDENTIFIERS = {"marstek_venus_system", "omnibattery_system"}


class InvalidPair(ValueError):
    """The pair does not identify a unique configured source and battery."""


def device_keys(device):
    # Omnibattery v2.0.0 infra/coordinator.py: identifiers use its device_key.
    return tuple(
        identity for domain, identity in getattr(device, "identifiers", ())
        if domain == PLATFORM and identity not in SYSTEM_IDENTIFIERS
    )


def metric_key(entry, device):
    ids = device_keys(device)
    if (getattr(entry, "platform", None) != PLATFORM
            or getattr(entry, "disabled_by", None) is not None
            or not ids or getattr(device, "disabled_by", None) is not None):
        return None
    # Match the complete registry unique ID, never a user-facing entity ID,
    # suffix, phase name, label, order, or current numeric value.
    keys = [
        k for k in METRICS
        if entry.domain == ("switch" if k == "battery_manual_mode" else "sensor")
        and any(entry.unique_id == f"{prefix}_{k}" for prefix in ids)
    ]
    return keys[0] if len(keys) == 1 else None


def ac_candidate(registry, devices, ref):
    if not isinstance(ref, str):
        return None
    item = registry.async_get(ref)
    device_id = getattr(item, "device_id", None)
    if device_id and metric_key(item, devices.async_get(device_id)) == "ac_power":
        return item
    return None


def ac_candidates(registry, devices):
    return [
        item.entity_id for item in registry.entities.values()
        if item.domain == "sensor" and item.platform == PLATFORM
        and getattr(item, "device_id", None)
        and metric_key(item, devices.async_get(item.device_id)) == "ac_power"
    ]


def _direct_device(registry, devices, source):
    item = registry.async_get(source)
    device_id = getattr(item, "device_id", None)
    device = devices.async_get(device_id) if device_id else None
    if device_keys(device) and getattr(device, "disabled_by", None) is None:
        return device_id
    return None


def _parsed_pairs(registry, devices, sources, pairs):
    source_ids = {eid for eid, _ in sources}
    if not isinstance(pairs, (tuple, list)) or len(pairs) > len(sources):
        raise InvalidPair
    resolved = {}
    seen_devices = set()
    for pair in pairs:
        if not isinstance(pair, dict):
            raise InvalidPair
        source = pair.get("power_source")
        anchor = ac_candidate(registry, devices, pair.get("omni_ac_power"))
        if not isinstance(source, str) or source not in source_ids or anchor is None:
            raise InvalidPair
        direct = _direct_device(registry, devices, source)
        if direct is not None and direct != anchor.device_id:
            raise InvalidPair
        if source in resolved or anchor.device_id in seen_devices:
            raise InvalidPair
        resolved[source] = anchor
        seen_devices.add(anchor.device_id)
    return resolved


def store_pairs(registry, devices, sources, pairs):
    """Keep the explicitly selected registry entry stable through entity renames."""
    explicit = _parsed_pairs(registry, devices, sources, pairs)
    associations = {
        source: explicit[source].device_id if source in explicit else _direct_device(registry, devices, source)
        for source, _ in sources
    }
    counts = Counter(ident for ident in associations.values() if ident is not None)
    if any(counts[a.device_id] > 1 for a in explicit.values()):
        raise InvalidPair
    return [
        {"power_source": source, "omni_ac_power": entry.id}
        for source, entry in explicit.items()
    ]


def suggested_pairs(registry, devices, sources, pairs):
    source_ids = {eid for eid, _ in sources}
    if not isinstance(pairs, (tuple, list)):
        return []
    out = []
    for p in pairs:
        if (not isinstance(p, dict) or not isinstance(p.get("power_source"), str)
                or p["power_source"] not in source_ids):
            continue
        anchor = ac_candidate(registry, devices, p.get("omni_ac_power"))
        if anchor is not None:
            out.append({"power_source": p["power_source"], "omni_ac_power": anchor.entity_id})
    return out


def associations(registry, devices, sources, pairs):
    # Resolve each still-valid stored link separately. A removed device
    # should not hide telemetry for another independently configured battery.
    anchored = {}
    ambiguous = set()
    for pair in pairs if isinstance(pairs, (tuple, list)) else ():
        try:
            chosen = _parsed_pairs(registry, devices, sources, (pair,))
        except InvalidPair:
            continue
        for source, item in chosen.items():
            if source in anchored:
                ambiguous.add(source)
            anchored[source] = item.device_id
    linked = {}
    for source, _ in sources:
        if source not in ambiguous:
            device_id = anchored.get(source) or _direct_device(registry, devices, source)
            if device_id:
                linked[source] = device_id
    counts = Counter(linked.values())
    return {source: ident for source, ident in linked.items() if counts[ident] == 1}


def telemetry(registry, device, device_id):
    candidates = {}
    for entry in entity_registry.async_entries_for_device(registry, device_id):
        if key := metric_key(entry, device):
            candidates.setdefault(key, []).append(entry.entity_id)
    return {key: items[0] for key, items in candidates.items() if len(items) == 1}
