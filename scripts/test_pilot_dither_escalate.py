#!/usr/bin/env python3
"""#1610: a dither-breaker trip that cannot break escalates instead.

Lane 6 traced #1596 (Void room 191, sealed): a 1-HP Wolfkin idled ~5,000
frames beside a still Nox Basilisk. break_dither tripped about every 540
frames, and each trip was a no-op:
  * The only hostile was shunned (#1141 / #1052) and picked straight back,
    because with every hostile shunned the nearest one wins. The detour then
    repeated the detour that had just failed.
  * The 240-frame detour returned the routed beat (the retreat, the very
    beat that made the shuttle) on every frame, because detour_too_close
    (#1495, 6 px) holds for every Claw lane pose on a 15x15 body.

Now:
  1. A detour that has deferred to the routed beat for DETOUR_DEFER_LIMIT
     beats counts as failed: the breaker commits to an escape step that does
     not close on the target instead.
  2. A trip whose shun leaves the same body as the only pick skips the
     detour and escapes at once.
  3. Control: with a second, distant hostile the shun re-picks it and the
     detour runs as before.

No ROM: synthetic observations on an open 20x17 floor.

  uv run --with pyboy python scripts/test_pilot_dither_escalate.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import (  # noqa: E402
    ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT, ACTION_UP)

TILES = [1] * (20 * 17)
WOLFKIN = 0
HERO = (80, 64)
BODY = {"slot": 5, "kind": 30, "x": 86, "y": 70, "hp": 40, "vx": 0, "vy": 0,
        "hitbox": 0xFF, "state": 0}
FAR = {"slot": 9, "kind": 2, "x": 24, "y": 120, "hp": 5, "vx": 0, "vy": 0,
       "hitbox": 0x66, "state": 0}
TRIP = pilot.DITHER_FRAMES
SPAN = pilot.DETOUR_FRAMES


def obs(hostiles):
    return {"x": HERO[0], "y": HERO[1], "hostiles": [dict(h) for h in hostiles],
            "tiles": TILES, "room": 191, "class_id": WOLFKIN}


def centre_gap(x, y, h):
    return abs(x + 8 - (h["x"] + 8)) + abs(y + 12 - (h["y"] + 8))


def drive(hostiles, wound=False):
    """Hold the hero still under a shuttling routed beat (UP/DOWN) past one
    trip. With ``wound`` the body loses 1 HP just before the trip, so #1141
    does not shun it. Returns [(elapsed, routed, out)] from the trip on."""
    pilot.reset_pilot()
    rows = []
    for t in range(TRIP + SPAN + 20):
        hs = [dict(h) for h in hostiles]
        if wound and t >= TRIP - 5:
            hs[0]["hp"] -= 1
        routed = ACTION_UP if t % 2 else ACTION_DOWN
        out = pilot.break_dither(obs(hs), routed, t)
        if t >= TRIP:
            rows.append((t, routed, out))
    return rows


def escape_run(rows):
    """(beats after the trip before the first escape beat, the escape pad,
    how many beats in a row hold it), or (None, 0, 0) with no escape."""
    for i, (_, routed, out) in enumerate(rows):
        if out & 0x0F and out & 0x0F != routed & 0x0F:
            pad, n = out & 0x0F, 0
            while i + n < len(rows) and rows[i + n][2] & 0x0F == pad:
                n += 1
            return i, pad, n
    return None, 0, 0


def touches(pad, body):
    """Poses of the pad's path with the hurtbox on the body (no margin)."""
    return sum(pilot.detour_too_close({"x": x, "y": y}, body, 0)
               for x, y in pilot._path(obs([body]), pad))


def moves_off(pad, body):
    """The pad ends farther off and out of contact, and touches the body on
    the fewest poses of any cardinal pad that does (the review's case: RIGHT
    crossed the 15x15 body to its far side, 15 of 24 poses in contact)."""
    def ok(p):
        path = pilot._path(obs([body]), p)
        ex, ey = path[-1]
        return (abs(ex - HERO[0]) + abs(ey - HERO[1]) >= pilot.DITHER_MIN_TRAVEL
                and centre_gap(ex, ey, body) > centre_gap(*HERO, body)
                and not pilot.detour_too_close({"x": ex, "y": ey}, body, 0))
    fair = [p for p in (ACTION_UP, ACTION_RIGHT, ACTION_DOWN, ACTION_LEFT) if ok(p)]
    return pad in fair and touches(pad, body) == min(touches(p, body) for p in fair)


def main() -> int:
    results = []
    assert pilot.detour_too_close(obs([BODY]), BODY), "fixture: the body must be inside the margin"

    # 1. The target was hit, so it is not shunned; the detour defers.
    rows = drive([BODY], wound=True)
    at, pad, held = escape_run(rows)
    limit = getattr(pilot, "DETOUR_DEFER_LIMIT", None)
    results.append((f"a deferring detour escalates: first escape {at} beats after the trip "
                    f"(defer limit {limit}), held {held} beats",
                    at is not None and limit is not None and at <= limit
                    and held >= pilot.DITHER_COMMIT))
    results.append((f"the escape step {pad:#04x} leaves the body by the shortest contact "
                    f"({touches(pad, BODY) if pad else '-'} poses; RIGHT, through it, "
                    f"{touches(ACTION_RIGHT, BODY)})",
                    at is not None and moves_off(pad, BODY)
                    and touches(pad, BODY) < touches(ACTION_RIGHT, BODY)))

    # 2. No damage, the only hostile: the shun re-picks it; no detour.
    rows = drive([BODY])
    at, pad, held = escape_run(rows)
    results.append((f"an only-body shun escapes at the trip itself (first escape {at} beats "
                    f"after it, pad {pad:#04x}, held {held} beats)",
                    at == 0 and held >= pilot.DITHER_COMMIT and moves_off(pad, BODY)))
    results.append(("and no detour is armed on the shunned body",
                    pilot._dither["detour"] is None))

    # 3. Control: a second, distant hostile takes the detour as before.
    pilot.reset_pilot()
    for t in range(TRIP + 1):
        routed = ACTION_UP if t % 2 else ACTION_DOWN
        pilot.break_dither(obs([BODY, FAR]), routed, t)
    results.append((f"with a second hostile the detour goes to it (slot "
                    f"{pilot._dither['detour']})", pilot._dither["detour"] == FAR["slot"]))

    ok = True
    for label, passed in results:
        print(f"  {'PASS' if passed else 'FAIL'}  {label}")
        ok &= bool(passed)
    print(f"[pilot-dither-escalate] {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
