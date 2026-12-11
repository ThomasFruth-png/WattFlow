"""Append-only accounting: measured energy deltas and their then-valid prices."""
from datetime import datetime, time, timedelta
from math import isfinite

CHANNELS = ("import", "export", "pv", "heater", "house", "battery_charge", "battery_discharge")
UNIT_TO_KWH = {"Wh": .001, "kWh": 1, "MWh": 1000}
MAX_PRICED_INTERVAL = 1800


def energy_value(value, unit):
    try:
        n = float(value) * UNIT_TO_KWH[unit]
    except (ValueError, KeyError, TypeError):
        return None
    return n if isfinite(n) and 0 <= n < 1e10 else None


def price_value(value, unit):
    unit = str(unit or "").strip().lower().replace(" ", "").replace("€", "eur")
    scale = {"eur/kwh": 1, "ct/kwh": .01, "cent/kwh": .01}.get(unit)
    try:
        n = float(value) * scale
    except (TypeError, ValueError):
        return None
    return n if isfinite(n) and -10 <= n <= 30 else None


class Ledger:
    def __init__(self, zone, saved=None):
        d = saved or {}
        self.zone = zone
        self.days = d.get("days", {})
        self.anchors = d.get("anchors", {})
        self.started = d.get("started")
        # No assumptions about the tariff while HA or the archive was offline.
        self.rates = []
        self.rate = None

    def snapshot(self):
        return {"days": self.days, "anchors": self.anchors, "started": self.started}

    def observe_price(self, now, new):
        if self.rates and now < self.rates[-1][0]:
            return
        if not self.rates or new != self.rate:
            self.rates.append((now, new))
            self.rate = new
            cutoff = now - 36 * 3600
            while len(self.rates) > 1 and self.rates[1][0] < cutoff:
                self.rates.pop(0)

    def _row(self, t):
        day = datetime.fromtimestamp(t, self.zone).date().isoformat()
        return self.days.setdefault(day, {"energy": {}, "unpriced": 0.0, "cost": 0.0,
                                         "tariffs": {}, "estimated": 0.0, "gaps": 0})

    def _parts(self, start, end, prices):
        # Split actual elapsed seconds, not 24h assumed per day (DST).
        cuts = {start, end}
        for t, _ in prices:
            if start < t < end:
                cuts.add(t)
        date = datetime.fromtimestamp(start, self.zone).date() + timedelta(days=1)
        border = datetime.combine(date, time.min, tzinfo=self.zone).timestamp()
        while border < end:
            if border > start:
                cuts.add(border)
            date += timedelta(days=1)
            border = datetime.combine(date, time.min, tzinfo=self.zone).timestamp()
        ordered = sorted(cuts)
        for t, n in zip(ordered, ordered[1:]):
            rate = next((p for x,p in reversed(prices) if x <= t), None)
            yield t, n, rate

    def observe_meter(self, channel, source, t, kwh):
        if channel not in CHANNELS or kwh is None:
            return False
        previous = self.anchors.get(channel)
        if previous is not None and previous[0] == source and t <= previous[1]:
            return False
        self.anchors[channel] = (source, t, kwh)
        if self.started is None:
            self.started = t
        if previous is None or previous[0] != source:
            # First reading and replacement meters form a baseline, not a charge.
            return True
        _, start, old = previous
        delta = kwh - old
        if delta < -1e-8:
            self._row(t)["gaps"] += 1
            return True
        if delta <= 1e-8:
            self._row(t)["energy"].setdefault(channel, 0.0)
            return True
        dt = t - start
        # Reject implausible counter jumps (>60kW equivalent with 0.1kWh tolerance).
        if delta > .1 + dt / 60:
            self._row(t)["gaps"] += 1
            return True
        long_gap = dt > MAX_PRICED_INTERVAL
        # For long gaps assign accrued energy to return day. Do not invent its date
        # or cost while we did not have usable observations.
        if long_gap:
            row = self._row(t)
            row["energy"][channel] = row["energy"].get(channel, 0.) + delta
            if channel == "import":
                row["unpriced"] += delta
            row["gaps"] += 1
            return True
        prices = self.rates if channel == "import" else ()
        parts = list(self._parts(start, t, prices))
        estimated = len(parts) > 1
        for a,b,rate in parts:
            row = self._row(a)
            qty = delta * (b-a) / dt
            row["energy"][channel] = row["energy"].get(channel, 0.) + qty
            if channel != "import":
                continue
            if rate is None:
                row["unpriced"] += qty
            else:
                row["cost"] += qty * rate
                key = str(rate)
                row["tariffs"][key] = row["tariffs"].get(key, 0.) + qty
                if estimated:
                    row["estimated"] += qty
        return True
