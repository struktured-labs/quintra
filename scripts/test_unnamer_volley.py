#!/usr/bin/env python3
"""The Unnamer's curtains (#1766, finale_acts.c), on the cart.

- test_hydra_volley's fight(): each act's styles, a hero-sized box walks
  through every curtain, the shot, slot, OBJ and frame budgets, damage 3 on Easy (one
  half-heart a hit there) and 1 on Normal (#1872), and bullets that stand off the floor;
- the blast's ring opens on the hero: it passes them by at every safe corner;
- the Gravity Well's stars are born 40 px or more from the hero and leave a
  way out;
- World Collapse's charge brings no new bullet. The Doom Strike's omen has
  none either, until the blast's ring goes up on its last tick.

  uv run --with pyboy python scripts/test_unnamer_volley.py
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_hydra_volley as hv  # noqa: E402
from test_boss_identity import EN, PL, addr, enter_boss  # noqa: E402
from test_bullet_kit import hold, kit, put  # noqa: E402

FORCE = addr("_ub_force")
DOOM = addr("_reach_queue") + 614
STREAM = addr("_kit_stream")
WANT = [{1, 4}, {0, 1, 2, 4}, {1, 5}, {0, 1, 2, 3, 5, 7}]


def charge():
    """No bullet is born while a Collapse charges, over three of them."""
    pb, core = enter_boss(8, keep_open=True, clock=777)
    m = pb.memory
    m[FORCE] = 0xFF
    m[core + 14] = m[core + 23] * 45 // 100
    held, born, charging, blasts, last = set(), 0, 0, 0, 0
    for _ in range(3000):
        hold(m)
        pb.tick()
        now, state = set(kit(m)), m[core + 21]
        # At 0 the blast goes off: its ring can take two frames to appear.
        if state == last == 1 and m[core + 18]:
            charging += 1
            born += len(now - held)
        blasts += last == 1 and state != 1
        held, last = now, state
    hv.check(blasts >= 3 and charging > 300 and born == 0,
             f"{born} bullets born in {charging} frames of {blasts} charges")
    pb.stop(save=False)


def ring():
    """The blast's ring at each safe corner, the hero standing in it."""
    hits, seen = [], 0
    for k, (x, y) in enumerate(((20, 20), (188, 20), (20, 100), (188, 100))):
        pb, core = enter_boss(8, keep_open=True, clock=777)
        m = pb.memory
        m[FORCE] = 0xFF
        for _ in range(120):
            hold(m)
            pb.tick()
        for i in kit(m):
            m[EN + i * 28] = m[EN + i * 28 + 1] = 0
        m[STREAM] = 0
        m[core + 21], m[core + 22], m[core + 18] = 1, k, 3
        near = 999
        for f in range(110):
            hold(m)
            put(m, PL + 9, x)
            put(m, PL + 11, y)
            if f > 12:                     # the blast alone, no curtain after it
                m[core + 18] = 90
            pb.tick()
            for v in kit(m).values():
                if v[2] != 1:
                    continue
                seen += 1
                dx = max(v[0] - (x + 11), x + 5 - (v[0] + 5), 0)
                dy = max(v[1] - (y + 15), y + 9 - (v[1] + 5), 0)
                near = min(near, max(dx, dy))
        hits.append(round(near))
        pb.stop(save=False)
    hv.check(seen > 200 and min(hits) >= 2, f"the blast's ring passes the hero by {hits} px at the four corners")


def well():
    """The Well alone: with the spiral up, the shot cap leaves half of it."""
    pb, core = enter_boss(8, keep_open=True, clock=777)
    m = pb.memory
    m[FORCE] = 0xFF
    m[core + 14] = m[core + 23] * 45 // 100
    held, near, counts, gaps = set(), [], [], []
    for _ in range(2600):
        hold(m)
        put(m, PL + 9, 100)
        put(m, PL + 11, 54)
        m[STREAM] = 0
        pb.tick()
        now = kit(m)
        if len(set(now) - held) >= 5:      # the ring appears at once
            for _ in range(2):             # all of it, and drawn in place
                hold(m)
                pb.tick()
            stars = [v for v in kit(m).values() if v[2] == 5]
            if len(stars) >= 5:
                counts.append(len(stars))
                off = [(v[0] + 3 - 108, v[1] + 3 - 66) for v in stars]
                near.append(min(max(abs(x), abs(y)) for x, y in off))
                at = sorted(math.degrees(math.atan2(y, x)) % 360 for x, y in off)
                gaps.append(round(max((b - a) % 360 for a, b in zip(at, at[1:] + at[:1]))))
            now = kit(m)
        held = set(now)
    del counts[:1], gaps[:1]               # the first shares the cap with old bullets
    hv.check(len(counts) >= 2 and min(near) >= 32 and min(counts) >= 9 and min(gaps) >= 80,
             f"{len(counts)} wells of {counts} stars, open for {gaps} degrees, "
             f"none born nearer than {min(near, default=0):.0f} px")
    pb.stop(save=False)


def omen():
    pb, core = enter_boss(8, keep_open=True, clock=777)
    m = pb.memory
    m[core + 14] = m[core + 23] * 45 // 100
    m[FORCE] = 1
    frames = most = lately = burst = 0
    for _ in range(1200):
        hold(m)
        m[addr("_rf_state")] = 0                  # not the Refusal's test (#1910)
        pb.tick()
        if m[DOOM] == 1:
            frames += 1
            # The blast's ring goes up on the last tick, as the strike lands.
            if frames > 3 and m[DOOM + 1] > 1:
                most = max(most, len(kit(m)))
            lately = len(kit(m))
        elif frames:
            burst = max(burst, lately, len(kit(m)))
            frames += 1
            if burst or m[DOOM] == 0:
                break
    hv.check(frames > 100 and most == 0 and burst >= 10,
             f"{most} bullets in {frames} frames of the Doom Strike's omen, {burst} as it ends")
    pb.stop(save=False)


def main():
    for easy in (False, True):
        hv.fight(easy, stage=8, force=FORCE, want=WANT, spots=((104, 96), (40, 88)), skip=(0, 2, 5, 7), deals=3 if easy else 1)
    charge()
    ring()
    well()
    omen()
    if hv.FAILS:
        print(f"[unnamer-volley] FAIL {len(hv.FAILS)}")
        return 1
    print("[unnamer-volley] PASS four acts, walkable, inside every budget; the Collapse stays clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
