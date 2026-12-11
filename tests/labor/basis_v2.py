"""ELWA-PV-Regelkern v0.2. Nur Simulation: kein Modbus, kein Home Assistant."""
from dataclasses import dataclass
from math import floor, isfinite


@dataclass(frozen=True)
class Settings:
    reserve_w: int = 25
    start_export_w: int = 200
    min_heat_w: int = 75  # Laborannahme, nicht am Gerät bestätigt
    max_w: int = 3500
    start_s: float = 12
    restart_s: float = 12
    rise_w_s: float = 120
    rise_deadband_w: int = 10
    max_gap_s: float = 5
    max_grid_age_s: float = 3
    max_elwa_age_s: float = 5
    max_batt_age_s: float = 12


@dataclass(frozen=True)
class Sample:
    value: float | None
    age_s: float


@dataclass(frozen=True)
class Inputs:
    grid: Sample  # +Bezug / -Einspeisung
    heater: Sample  # gemessene Ist-Leistung der ELWA, nicht Modbus-Sollwert
    batt_l1: Sample  # +Ladung / -Entladung
    batt_l3: Sample
    ready: bool | None  # True nur bei bestätigter Freigabe für PV-Überschussbetrieb


@dataclass(frozen=True)
class Result:
    watts: int
    reason: str
    budget_w: float | None = None


def fresh(s: Sample, limit: float, lo: float, hi: float) -> bool:
    return (s.value is not None and isfinite(s.value)
            and isfinite(s.age_s) and 0 <= s.age_s <= limit
            and lo <= s.value <= hi)


class Controller:
    def __init__(self, cfg: Settings = Settings()):
        if not (0 < cfg.min_heat_w <= cfg.max_w <= 3500
                and cfg.start_export_w >= cfg.min_heat_w + cfg.reserve_w
                and cfg.reserve_w >= 0 and cfg.rise_w_s > 0):
            raise ValueError("Ungültige Leistungsgrenzen")
        self.c = cfg
        self.last_t: float | None = None
        self.last_w = 0
        self.stable_since: float | None = None
        self.restart_at = 0.0

    def stop(self, t: float, reason: str, budget: float | None = None) -> Result:
        if self.last_w:
            self.restart_at = t + self.c.restart_s
        self.last_w = 0
        self.stable_since = None
        return Result(0, reason, budget)

    def update(self, t: float, x: Inputs) -> Result:
        if not isfinite(t) or t < 0 or (self.last_t is not None and t <= self.last_t):
            raise ValueError("Zeitangaben müssen endlich, positiv und streng steigend sein")
        c = self.c
        dt = 0 if self.last_t is None else t - self.last_t
        self.last_t = t

        for label, src, age, lo, hi in (
            ("Netzzähler", x.grid, c.max_grid_age_s, -50000, 50000),
            ("ELWA-Istleistung", x.heater, c.max_elwa_age_s, -5, 4000),
            ("Akku L1", x.batt_l1, c.max_batt_age_s, -5000, 5000),
            ("Akku L3", x.batt_l3, c.max_batt_age_s, -5000, 5000),
        ):
            if not fresh(src, age, lo, hi):
                return self.stop(t, label + ": Messwert fehlt, alt oder unplausibel")
        if x.ready is not True:
            return self.stop(t, "PV-Heizen nicht freigegeben (Temperatur/Status)")
        if dt > c.max_gap_s:
            return self.stop(t, "Regelpause: neu qualifizieren")

        assert x.heater.value is not None and x.grid.value is not None
        assert x.batt_l1.value is not None and x.batt_l3.value is not None
        # Die Ladeleistung ist im Netzsaldo bereits enthalten. Entladung der
        # einzelnen Akkus getrennt zählen; die Ladung von L1 darf L3 nicht verdecken.
        discharge = max(0, -x.batt_l1.value) + max(0, -x.batt_l3.value)
        # Gedachter Export, wenn die Akkus keine Leistung abgeben würden.
        # Der echte, vorzeichenbehaftete Netzwert kommt ungefiltert vom Shelly.
        # Ein korrigierter OmniBattery-Netzsensor wäre hier die falsche Quelle.
        no_discharge_export = -x.grid.value - discharge
        budget = min(c.max_w, max(0.0, max(0.0, x.heater.value)
                                  + no_discharge_export - c.reserve_w))
        if self.last_w == 0:
            if t < self.restart_at:
                return self.stop(t, "Wiederanlaufpause", budget)
            # Kein Start allein auf Grund externer/unklarer Heizleistung.
            if no_discharge_export < c.start_export_w or budget < c.min_heat_w:
                return self.stop(t, "Kein ausreichender freier Überschuss zum Start", budget)
            if self.stable_since is None:
                self.stable_since = t
            if t - self.stable_since < c.start_s:
                return Result(0, "Startüberschuss wird bestätigt", budget)
            # Kleiner erster Schritt: gibt dem schnelleren Akku-Regler Zeit.
            self.last_w = c.min_heat_w
            return Result(self.last_w, "PV-Heizen gestartet", budget)

        measured_cap = floor(budget)
        if measured_cap < c.min_heat_w:
            return self.stop(t, "Überschuss reicht nicht zum Heizen", budget)
        if measured_cap < self.last_w:
            self.last_w = measured_cap
            return Result(self.last_w, "Sofort reduziert: weniger PV nach Akkuabzug" if discharge
                          else "Sofort reduziert: weniger freier Überschuss", budget)
        if measured_cap - self.last_w < c.rise_deadband_w:
            return Result(self.last_w, "Sollwert stabil", budget)
        if self.last_w - x.heater.value > max(30, round(self.last_w * .05)):
            return Result(self.last_w, "Kein Erhöhen: Istleistung folgt noch nicht", budget)

        self.last_w = min(measured_cap, self.last_w + floor(c.rise_w_s * dt))
        return Result(self.last_w, "Freien Überschuss langsam übernehmen", budget)
