"""ELWA-PV-Regelkern v0.4. Nur Simulation: kein Modbus, kein Home Assistant."""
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
    reserve_deadband_w: int = 15
    small_import_w: int = 75
    small_import_confirm_s: float = 2
    recovery_after_drop_s: float = 4
    max_up_skew_s: float = 1.5
    confirm_rise_s: float = 3
    max_ramp_elapsed_s: float = 3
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
    extra_batteries: tuple[Sample, ...] = ()

    @property
    def battery_samples(self) -> tuple[Sample, ...]:
        return (self.batt_l1, self.batt_l3, *self.extra_batteries)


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
        self.last_change_t: float | None = None
        self.recovery_at = 0.0
        self.up_sample: tuple[float, float, int] | None = None
        self.small_import_since: float | None = None

    def stop(self, t: float, reason: str, budget: float | None = None) -> Result:
        if self.last_w:
            self.restart_at = t + self.c.restart_s
            self.last_change_t = t
        self.last_w = 0
        self.up_sample = None
        self.stable_since = None
        self.small_import_since = None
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
            *((f"Akku {i}", reading, c.max_batt_age_s, -5000, 5000)
              for i, reading in enumerate(x.battery_samples, 1)),
        ):
            if not fresh(src, age, lo, hi):
                return self.stop(t, label + ": Messwert fehlt, alt oder unplausibel")
        if x.ready is not True:
            return self.stop(t, "PV-Heizen nicht freigegeben (Temperatur/Status)")
        if dt > c.max_gap_s:
            return self.stop(t, "Regelpause: neu qualifizieren")

        assert x.heater.value is not None and x.grid.value is not None
        assert all(r.value is not None for r in x.battery_samples)
        # Die Ladeleistung ist im Netzsaldo bereits enthalten. Entladung der
        # einzelnen Akkus getrennt zählen; die Ladung von L1 darf L3 nicht verdecken.
        discharge = sum(max(0, -r.value) for r in x.battery_samples if r.value is not None)
        # Gedachter Export, wenn die Akkus keine Leistung abgeben würden.
        # Der echte, vorzeichenbehaftete Netzwert kommt ungefiltert vom Shelly.
        # Ein korrigierter OmniBattery-Netzsensor wäre hier die falsche Quelle.
        no_discharge_export = -x.grid.value - discharge
        budget = min(c.max_w, max(0.0, max(0.0, x.heater.value)
                                  + no_discharge_export - c.reserve_w))
        if self.last_w == 0:
            # Kein Start allein auf Grund externer/unklarer Heizleistung.
            if no_discharge_export < c.start_export_w or budget < c.min_heat_w:
                return self.stop(t, "Kein ausreichender freier Überschuss zum Start", budget)
            if self.stable_since is None:
                self.stable_since = t
            if t < self.restart_at:
                return Result(0, "Wiederanlaufpause", budget)
            if t - self.stable_since < c.start_s:
                return Result(0, "Startüberschuss wird bestätigt", budget)
            # Kleiner erster Schritt: gibt dem schnelleren Akku-Regler Zeit.
            self.last_w = c.min_heat_w
            self.last_change_t = t
            self.up_sample = None
            return Result(self.last_w, "PV-Heizen gestartet", budget)

        grid_t = t - x.grid.age_s
        heater_t = t - x.heater.age_s
        pair_t = min(grid_t, heater_t)
        close_pair = abs(grid_t - heater_t) <= c.max_up_skew_s
        since_cmd = float("inf") if self.last_change_t is None else t - self.last_change_t
        post_command = self.last_change_t is None or pair_t > self.last_change_t
        follows = abs(self.last_w - x.heater.value) <= max(30, round(self.last_w * .05))
        # Vor und nach einem Stellschritt gemessene Istwerte nicht mischen.
        # Bei neu gemessenem Bezug (auch nach Akkuabzug) trotzdem sofort bremsen.
        coherent_down = close_pair and post_command and (follows or since_cmd >= 5)
        measured_cap = floor(budget)

        # Keine Heizänderung wegen ein bisschen weniger Reserve, solange
        # nach der Messung weiter eingespeist wird und kein Akku liefert.
        if (discharge == 0 and close_pair and post_command and follows
                and 0 < self.last_w - measured_cap <= c.reserve_deadband_w
                and no_discharge_export >= max(0, c.reserve_w - c.reserve_deadband_w)):
            self.small_import_since = None
            self.up_sample = None
            return Result(self.last_w, "Kleine Exportschwankung: Sollwert bleibt")

        # Eine einzelne leichte Bezugsspitze nicht mit einem Wolkensprung
        # verwechseln. Zeit an tatsächlich neuen Netzmessungen festmachen;
        # ein größerer Bezug oder gemessene Entladung umgeht diese Ausnahme.
        if discharge == 0 and 0 < x.grid.value <= c.small_import_w:
            if self.small_import_since is None or grid_t < self.small_import_since:
                self.small_import_since = grid_t
            if grid_t - self.small_import_since < c.small_import_confirm_s:
                self.up_sample = None
                return Result(self.last_w, "Kurze Bezugsspitze: Sollwert bleibt")
        else:
            self.small_import_since = None
        if measured_cap < self.last_w and not coherent_down:
            self.up_sample = None
            if (no_discharge_export < 0
                    and (self.last_change_t is None or grid_t > self.last_change_t)):
                measured_cap = max(0, floor(self.last_w + no_discharge_export - c.reserve_w))
                budget = None
            else:
                return Result(self.last_w, "Messversatz nach Stellschritt: nicht nachregeln")
        if measured_cap < c.min_heat_w:
            return self.stop(t, "Überschuss reicht nicht zum Heizen", budget)
        if measured_cap < self.last_w:
            self.last_w = measured_cap
            self.last_change_t = t
            self.recovery_at = t + c.recovery_after_drop_s
            self.up_sample = None
            return Result(self.last_w, "Sofort reduziert: weniger PV nach Akkuabzug" if discharge
                          else "Sofort reduziert: weniger freier Überschuss", budget)

        if measured_cap - self.last_w < c.rise_deadband_w:
            self.up_sample = None
            return Result(self.last_w, "Sollwert stabil", budget)
        if t < self.recovery_at:
            self.up_sample = None
            return Result(self.last_w, "Kurz auf stabilen Überschuss warten", budget)

        # Nach einem Befehl für die nächste Erhöhung nur passende, neuere
        # Netz- und ELWA-Werte verwenden. Ein Doppelpoll ist kein zweiter Messpunkt.
        if not close_pair or not post_command:
            self.up_sample = None
            return Result(self.last_w, "Kein Erhöhen: Messwerte noch nicht synchron", budget)
        if not follows:
            self.up_sample = None
            return Result(self.last_w, "Kein Erhöhen: Istleistung folgt noch nicht", budget)

        p = self.up_sample
        if p is None:
            self.up_sample = (pair_t, pair_t, measured_cap)
            return Result(self.last_w, "Auf stabilen Überschuss warten", budget)
        started, previous_pair, cap = p
        if pair_t <= previous_pair:
            return Result(self.last_w, "Auf frischen Messpunkt warten", budget)
        confirmed_cap = min(cap, measured_cap)
        self.up_sample = (started, pair_t, confirmed_cap)
        if pair_t - started < c.confirm_rise_s:
            return Result(self.last_w, "Auf stabilen Überschuss warten", budget)
        elapsed = dt if self.last_change_t is None else t - self.last_change_t
        step = floor(c.rise_w_s * min(elapsed, c.max_ramp_elapsed_s))
        if step <= 0:
            return Result(self.last_w, "Sollwert stabil", budget)
        self.last_w = min(confirmed_cap, self.last_w + step)
        self.last_change_t = t
        self.up_sample = None
        return Result(self.last_w, "Freien Überschuss langsam übernehmen", budget)
