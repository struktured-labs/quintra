"""Per-bar gains a listener hears (#1557): density compensation.

A bar's console level follows how many notes and drum hits it plays far
more than its gain: with every bar at full gain, the render's per-bar RMS
correlates with the take's at 0.01-0.55. So a gain mapped from the take's
RMS alone is not what anyone hears. The calibration measures each bar's
level at full gain (D) and sets the gain that puts that bar's heard level
on a line through the take's: gain/15 = (take/loud + o) / (c * D), capped
at 15. heard_r is a correlation, so the line need not pass through 0: an
offset o < 0 expands the dynamics (a quiet bar drops further than in
proportion), which a bar capped at 15 cannot do upward. (o, c) are the
pair whose predicted heard levels best follow the take while the song's
mean level stays at FLOOR of full; no bar is louder than it plays today.

The measurement is a stored input beside the IR (<song>.cal.json), written
by scripts/song_calibrate.py and never by the gate, so the gate cannot
calibrate itself. Its fields, one value a bar, DC-blocked RMS as
score.bar_features reads it:
  take      the take
  full      the cart with every bar at gain 15
  pass      the cart at pass_gains (the first compensated gains), whose
            per-bar ratio to full corrects what a gain step really does to
            that bar (a short envelope at a lower start volume dies sooner)
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

GAIN_FULL = 15
FLOOR = 0.60            # the song's mean level, of its level at full gain
SILENT = 0.02           # a take bar this far under its loud bars is silence
CORR_MIN, CORR_MAX = 0.5, 2.0


def path_for(ir: Path) -> Path:
    name = ir.name[:-len(".ir.json")] if ir.name.endswith(".ir.json") else ir.stem
    return ir.with_name(f"{name}.cal.json")


def load(ir: Path) -> dict | None:
    p = path_for(ir)
    return json.loads(p.read_text()) if p.exists() else None


def save(ir: Path, cal: dict) -> Path:
    p = path_for(ir)
    p.write_text(json.dumps({k: ([round(float(x), 6) for x in v] if isinstance(v, list) else v)
                             for k, v in cal.items()}, indent=1) + "\n")
    return p


def _corr(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else 0.0


def effective_full(cal: dict) -> np.ndarray:
    """Each bar's level at full gain, corrected by the pass render: a bar
    that played at gain g sounded pass / (g/15 * full) of its share, and that
    factor carries to the gain it gets next."""
    full = np.asarray(cal["full"], dtype=float)
    if "pass" not in cal:
        return full
    sounded = np.asarray(cal["pass"], dtype=float)
    g = np.asarray(cal["pass_gains"], dtype=float)
    want = g / GAIN_FULL * full
    ok = (g > 0) & (want > 1e-6)
    k = np.ones_like(full)
    k[ok] = np.clip(sounded[ok] / want[ok], CORR_MIN, CORR_MAX)
    return full * k


OFFSETS = np.round(np.linspace(-0.9, 0.5, 29), 2)   # o, in loud-bar units


def gains(cal: dict, floor: float = FLOOR) -> list[int]:
    """The gain (0..15) a bar. A silent take bar is 0; every other bar is at
    least 1. Over offsets o and scales c that keep the mean level >= floor,
    the gains whose predicted heard levels best follow the take."""
    # A song's calibration may raise its own floor (Briar v3: louder bars);
    # the others keep FLOOR.
    floor = float(cal.get("floor", floor))
    take = np.asarray(cal["take"], dtype=float)
    full = effective_full(cal)
    if not (np.isfinite(take).all() and np.isfinite(full).all()):
        raise ValueError("calibration levels must be finite")
    n = len(take)
    loud = float(np.percentile(take, 95)) or 1.0
    silent = take <= SILENT * loud
    best = None
    for o in OFFSETS if (~silent).any() else []:
        target = take / loud + o
        if (target[~silent] <= 0).any():
            continue
        ratio = target / np.maximum(full, 1e-6)
        for c in np.quantile(ratio[~silent], np.linspace(0.3, 1.0, 71)):
            g = np.clip(np.round(GAIN_FULL * ratio / c), 1, GAIN_FULL).astype(int)
            g[silent] = 0
            lvl = g / GAIN_FULL * full
            level = float(lvl.mean() / full.mean()) if full.mean() > 0 else 1.0
            if level < floor:
                continue
            r = _corr(lvl, take)
            if best is None or r > best[0] + 1e-12:
                best = (r, g)
    if best is None:          # nothing keeps the floor: today's full level
        g = np.full(n, GAIN_FULL, dtype=int)
        g[silent] = 0
        return [int(x) for x in g]
    return [int(x) for x in best[1]]
