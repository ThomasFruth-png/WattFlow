"""Vergleich im geschlossenen synthetischen Regelkreis, nicht am Gerät."""
import csv
from pathlib import Path
import basis_v2 as v2
import basis_v3 as v3
import regler as v4


def available(t, case):
    if t < 50:
        return 1250
    if t < 110:
        if case == "schnell":
            return 320 if (t - 50) % 6 < 4 else 1600
        if case == "mittel":
            return 320 if (t - 50) % 14 < 7 else 1600
        if case == "stufen":
            return 400 + ((t - 50) // 10 % 3) * 280
        raise ValueError(case)
    return 1250


def run(module, case, grid_delay=1, elwa_delay=0, actuator_delay=1):
    ctrl = module.Controller()
    watts = 0
    actual, grid, pending, result = {}, {}, {}, []
    for t in range(165):
        watts = pending.pop(t, watts)
        surplus = available(t, case)
        actual[t] = watts
        grid[t] = watts - surplus
        g_t = max(0, t - grid_delay)  # Netzsensor einmal pro Sekunde
        h_t = max(0, ((t - elwa_delay) // 2) * 2)  # ELWA-Istwert alle zwei Sekunden
        S = module.Sample
        x = module.Inputs(S(grid[g_t], t - g_t), S(actual[h_t], t - h_t),
                          S(0, 0), S(0, 0), True)
        update = ctrl.update(t, x)
        pending[t + actuator_delay] = update.watts
        result.append((t, surplus, watts, grid[t], update.watts, update.reason))
    return result


def stats(rows):
    cloud = [r for r in rows if 50 <= r[0] < 110]
    cmds = [r[4] for r in cloud]
    directions = [(b > a) - (b < a) for a, b in zip(cmds, cmds[1:]) if a != b]
    reversals = sum(a != b for a, b in zip(directions, directions[1:]))
    return dict(import_wh=sum(max(0, r[3]) for r in cloud) / 3600,
                export_wh=sum(max(0, -r[3]) for r in cloud) / 3600,
                heat_wh=sum(r[2] for r in cloud) / 3600,
                directions=reversals, stable_export_w=-rows[-1][3])


if __name__ == "__main__":
    with Path("Wolkentest.csv").open("w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["variante", "messfall", "regler", "zeit_s", "freies_pv_w", "elwa_ist_w",
                      "netz_w", "elwa_soll_w", "grund"])
        for case in ("schnell", "mittel", "stufen"):
            for name, delays in (("normal", (1, 0, 1)), ("verzoegert", (1, 1, 2))):
                for release, module in (("v2", v2), ("v3", v3), ("v4", v4)):
                    rows = run(module, case, *delays)
                    print(case, name, release, stats(rows))
                    out.writerows((case, name, release, *r) for r in rows)
