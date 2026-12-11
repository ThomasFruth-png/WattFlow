"""One optional, deliberately armed Modbus writer for the AC ELWA 2 pilot setup."""
import asyncio
from dataclasses import replace
from math import isfinite
from time import monotonic

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry

from .regler import Controller, fresh

LEGACY_WRITERS = (
    "elwa_http_stop_v2", "elwa_schneller_regler_1_s_ramp_throttle_hold",
    "elwa_guard_import_softstop_v1", "elwa_guard_battery_discharge_stop_v1",
    "elwa_guard_low_export_stop_v1", "elwa_keepalive_during_hold",
    "elwa_reapply_target_after_hold",
)
HUB = "elwa_modbus"
SLAVE = 1
REGISTER = 1000
INTERVAL = 3.0
ECHO_AGE = 12.0
ECHO_WAIT = 12.0
MANUAL_MAX_MIN = 30
COMMUNICATION_FAILURE = "0 W am Modbus nicht bestätigt; Abschaltung am Gerät prüfen"
COMMAND_FAILURE = "Letzte Modbus-Vorgabe nicht bestätigt – Steuerung aus"
REGISTER_CONFIRMED = "confirmed"
REGISTER_PENDING = "pending"
REGISTER_UNCONFIRMED = "unconfirmed"
STOP_OWNERSHIP_LOST = "ownership_lost"
OWNERSHIP_FAILURE = "Altregler nicht sicher aus: neue Steuerung sendet nichts"


def legacy_clear(hass):
    """Match stable YAML ids rather than renamed dashboard entity ids."""
    reg = entity_registry.async_get(hass)
    for unique in LEGACY_WRITERS:
        eid = reg.async_get_entity_id("automation", "automation", unique)
        state = hass.states.get(eid) if eid else None
        if state is None or state.state != "off" or state.attributes.get("current") != 0:
            return False
    return True


def verified_setup(hass, opts):
    """Install/setup are dry; allow arming only after this site's handover."""
    if opts.get("verified_legacy") is not True:
        return False
    if not 10 <= opts.get("confirmed_timeout_s", 0) <= 30:
        return False
    if not 100 <= opts.get("trial_cap_w", 0) <= 3500:
        return False
    readback = opts.get("register_feedback")
    rec = entity_registry.async_get(hass).async_get(readback) if readback else None
    return (rec is not None and rec.platform == "modbus"
            and rec.unique_id == "elwa_modbus_leistungsvorgabe"
            and hass.services.has_service("modbus", "write_register"))


def inputs_ok(c, x):
    return (x.ready is not None
            and fresh(x.grid, c.max_grid_age_s, -50000, 50000)
            and fresh(x.heater, c.max_elwa_age_s, -5, 4000)
            and all(fresh(b, c.max_batt_age_s, -5000, 5000) for b in x.battery_samples))


class LiveWriter:
    """No restoration, writes only after switch-on, serializes sends and stops."""
    def __init__(self, base, send, ownership, can_arm, trial_cap, clock=monotonic):
        cap = min(base.max_w, trial_cap)
        self.settings = replace(base, max_w=cap, max_batt_age_s=min(base.max_batt_age_s, 12))
        self.send = send
        self.ownership = ownership
        self.can_arm = can_arm
        self.clock = clock
        self.lock = asyncio.Lock()
        self.active = False
        self.last_sent = None
        self.last_send_at = None
        self.mismatch_at = None
        self.reason = ""
        self.fault = False
        self.core = None
        self.manual_until = None
        self.manual_target = None
        self.stop_status = None
        self.stop_requested_at = None

    @property
    def manual_min(self):
        return max(100, self.settings.min_heat_w)

    def _arm_locked(self, inputs, echo, settings):
        if not self.can_arm():
            raise HomeAssistantError("Zuerst die geprüfte Übergabe in den Integrationsoptionen einrichten.")
        if not self.ownership():
            raise HomeAssistantError(OWNERSHIP_FAILURE)
        if not inputs_ok(self.settings, inputs):
            raise HomeAssistantError("Keine Heizfreigabe oder Messwerte fehlen. Vorschau bleibt aktiv.")
        if not fresh(echo, ECHO_AGE, 0, 3500) or echo.value != 0:
            raise HomeAssistantError("Die ELWA muss vor der Übergabe am Modbus-Sollwert 0 W melden.")
        if inputs.heater.value > 15:
            raise HomeAssistantError("Istleistung zeigt noch Heizen. Vor der Übergabe auf Standby warten.")
        self.core = Controller(settings)
        self.last_send_at = None
        self.last_sent = 0
        self.mismatch_at = None
        self.reason = ""
        self.fault = False
        self.stop_status = None
        self.stop_requested_at = None
        self.active = True

    async def arm(self, inputs, echo):
        async with self.lock:
            if self.manual_until is not None:
                raise HomeAssistantError("Zuerst den manuellen Betrieb beenden.")
            if not self.active:
                self._arm_locked(inputs, echo, self.settings)

    async def start_manual(self, t, inputs, echo, power_w, duration_min):
        async with self.lock:
            if self.active:
                raise HomeAssistantError("Laufenden Betrieb zuerst beenden.")
            if type(power_w) is not int or not self.manual_min <= power_w <= self.settings.max_w:
                raise HomeAssistantError(f"Leistungsgrenze: {self.manual_min}–{self.settings.max_w} W.")
            if type(duration_min) is not int or not 1 <= duration_min <= MANUAL_MAX_MIN:
                raise HomeAssistantError(f"Laufzeit: 1–{MANUAL_MAX_MIN} Minuten.")
            self._arm_locked(inputs, echo, replace(self.settings, max_w=power_w))
            self.manual_until = t + duration_min * 60
            self.manual_target = power_w

    def _no_stop_ack(self):
        self.stop_status = REGISTER_UNCONFIRMED
        self.fault = True
        if COMMUNICATION_FAILURE not in self.reason:
            self.reason += " | " + COMMUNICATION_FAILURE

    def _stop_lost_ownership(self):
        self.stop_status = STOP_OWNERSHIP_LOST
        self.fault = True
        self.reason = OWNERSHIP_FAILURE

    async def _stop_locked(self, why, send_zero=True, fault=False, t=None):
        if not self.active:
            # Preview never writes, and repeating Off never acquires ownership.
            return
        self.active = False
        self.manual_until = None
        self.manual_target = None
        self.reason = why
        self.fault = fault
        self.last_sent = None
        self.stop_requested_at = None
        # If the legacy writer has taken over, don't race it with our own writes.
        if not send_zero or not self.ownership():
            self._stop_lost_ownership()
            return
        requested = t if t is not None else self.clock()
        try:
            await self.send(0)
        except Exception:
            self._no_stop_ack()
        else:
            self.stop_requested_at = requested
            self.stop_status = REGISTER_PENDING

    def _check_stopped_echo(self, t, echo):
        if self.stop_status != REGISTER_PENDING:
            return
        if not self.ownership():
            # The stop can no longer be verified independently of another writer.
            self._stop_lost_ownership()
        elif (fresh(echo, ECHO_AGE, 0, 3500) and echo.value == 0
              and self.stop_requested_at < t - echo.age_s <= self.stop_requested_at + ECHO_WAIT):
            self.stop_status = REGISTER_CONFIRMED
        elif t - self.stop_requested_at >= ECHO_WAIT:
            self._no_stop_ack()

    async def stop(self, why="Steuerung ausgeschaltet – Vorschau"):
        async with self.lock:
            await self._stop_locked(why)

    async def stop_manual(self):
        async with self.lock:
            if self.manual_until is not None:
                await self._stop_locked("Manueller Betrieb beendet – Vorschau")

    async def tick(self, t, x, echo):
        async with self.lock:
            if not self.active:
                self._check_stopped_echo(t, echo)
                return None
            if not self.ownership():
                await self._stop_locked(OWNERSHIP_FAILURE, send_zero=False, fault=True, t=t)
                return None
            if self.manual_until is not None and t >= self.manual_until:
                # Deadline is absolute and checked before any nonzero/keep-alive write.
                await self._stop_locked("Manuelle Laufzeit abgelaufen – Vorschau", t=t)
                return None
            if not self.can_arm() or not fresh(echo, ECHO_AGE, 0, 3500):
                await self._stop_locked("Modbus-Rückmeldung fehlt – Steuerung aus", fault=True, t=t)
                return None
            if not inputs_ok(self.settings, x):
                await self._stop_locked("Freigabe oder Messwert fehlt – Steuerung aus", fault=True, t=t)
                return None
            if self.last_send_at is not None and t - self.last_send_at > 6:
                await self._stop_locked("Regeltakt unterbrochen – Steuerung aus", fault=True, t=t)
                return None
            pending = echo.value != self.last_sent
            if pending and self.mismatch_at is None:
                self.mismatch_at = self.last_send_at if self.last_send_at is not None else t
            if not pending:
                self.mismatch_at = None
            if pending and t - self.mismatch_at >= ECHO_WAIT:
                await self._stop_locked(COMMAND_FAILURE, fault=True, t=t)
                return None
            if self.last_send_at is not None and t - self.last_send_at < INTERVAL:
                return None
            before = self.core.last_w
            before_change = self.core.last_change_t
            try:
                result = self.core.update(t, x)
            except Exception:
                await self._stop_locked("Interner Regelfehler – Steuerung aus", fault=True, t=t)
                return None
            watts = result.watts
            if pending and watts > self.last_sent:
                # Readback of the previous command is required before any increase.
                self.core.last_w = before
                self.core.last_change_t = before_change
                self.core.up_sample = None
                watts = self.last_sent
                result = replace(result, watts=watts, reason="Warte auf Modbus-Rückmeldung")
            ceiling = self.settings.max_w if self.manual_target is None else self.manual_target
            if not isinstance(watts, int) or not isfinite(watts) or not 0 <= watts <= ceiling:
                await self._stop_locked("Unplausibler Sollwert – Steuerung aus", fault=True, t=t)
                return None
            try:
                # All output, including keep-alive and emergency zero, shares one lock.
                await self.send(watts)
            except Exception:
                await self._stop_locked(COMMAND_FAILURE, fault=True, t=t)
                return None
            self.last_sent = watts
            self.last_send_at = t
            return result
