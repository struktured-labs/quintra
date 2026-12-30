#!/usr/bin/env python3
"""The Kiln King's fight charges only for what can be dodged (#1823).

Live ROM, Normal and Easy:

  * pack: between the drills a Kilnback walks over whoever stands in its way,
    and nothing on the floor says so. That costs nothing; walking into one
    costs half a heart. In a drill's marked charge it costs a still hero too;
  * body: his shut kiln costs boss_touch.c's price for him, one heart on both
    difficulties since #1997 (half a heart before);
  * orb: in Act IV it is spat only at a hero at least NEAR px from its mouth, on
    one axis or the other. Under the kiln it used to start 10 px away. From
    further off it still comes.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_kiln_fair.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_boss_identity import PL, addr, enter_boss, put16  # noqa: E402
from test_bullet_kit import kit  # noqa: E402
from test_kiln_curtain import ACT, FORCE, TX, TY, hold, kiln  # noqa: E402
from boss_touch_table import EASY, NORMAL  # noqa: E402

PATTERN, TIMER, ALIVE = (addr(s) for s in ("_cinder_pattern", "_cinder_timer", "_cinder_pack_alive"))
PX, PY, OPEN = addr("_cinder_pack_x"), addr("_cinder_pack_y"), addr("_kiln_door")
WHEEL, WALL = 0, 4                     # a loose formation, a drill
HERO = (100, 60)
ORB, NEAR = 6, 24
bad = []


def check(ok, what):
    print(f"[kiln-fair] {'PASS' if ok else 'FAIL'} {what}")
    if not ok:
        bad.append(what)


def touch(easy, pattern, press):
    """Half-hearts lost to a Kilnback set on the hero's right half."""
    pb, _ = enter_boss(2, keep_open=True, clock=777, easy=easy)
    m = pb.memory

    def stand(at, dx):
        m[PATTERN], m[TIMER], m[ALIVE] = pattern, 60, 5
        put16(pb, PL + 9, HERO[0])
        put16(pb, PL + 11, HERO[1])
        for i in range(5):
            m[PX + i], m[PY + i] = (HERO[0] + dx, HERO[1] - 1) if i == at else (190, 100)
    for _ in range(70):                 # past the 48 ticks after an open vent
        m[PL + 15], m[PL + 2] = 30, m[PL + 1]
        stand(9, 0)
        pb.tick()
    lost = 0
    if press:
        pb.button_press("right")
    for _ in range(12):
        m[PL + 15] = m[PL + 20] = 0
        m[PL + 2] = m[PL + 1]
        stand(0, 5)
        pb.tick()
        lost = max(lost, m[PL + 1] - m[PL + 2])
    pb.stop(save=False)
    return lost


def body(easy):
    """What the shut kiln costs a hero who walks up into it."""
    pb, _, _ = kiln(easy)
    m, lost = pb.memory, 0
    pb.button_press("up")
    for f in range(120):
        m[FORCE] = 0xFF
        m[OPEN] = 0
        if f < 60:
            hold(m)
        else:
            m[PL + 15], m[PL + 2] = 0, m[PL + 1]
        put16(pb, PL + 9, m[TX] * 8 + 24)
        put16(pb, PL + 11, m[TY] * 8 + 32)
        pb.tick()
        lost = max(lost, m[PL + 1] - m[PL + 2])
    pb.stop(save=False)
    return lost


def orbs(easy):
    """(nearest an orb starts to a hero under the kiln, orbs from further off)."""
    pb, boss, top = kiln(easy)
    m = pb.memory
    m[boss + 14] = top * 20 // 100
    nearest, far = 99, 0
    for spot in ("under", "far"):
        held = set()
        for f in range(1100):
            hold(m)
            m[FORCE] = 0xFF
            m[boss + 14] = max(1, top * 20 // 100)
            bx, by = m[TX] * 8, m[TY] * 8
            if spot == "under":
                put16(pb, PL + 9, bx + 24)
                put16(pb, PL + 11, min(112, by + 44))
            else:
                put16(pb, PL + 9, 8 if bx > 80 else 200)
                put16(pb, PL + 11, 112 if by < 60 else 16)
            pb.tick()
            now = {i: v for i, v in kit(m).items() if v[2] == ORB}
            if m[ACT] == 3:
                for i in set(now) - held:
                    x, y = now[i][0] + 8, now[i][1] + 8
                    gap = max(abs(m[PL + 9] + 8 - x), abs(m[PL + 11] + 12 - y))
                    if spot == "under":
                        nearest = min(nearest, gap)
                    else:
                        far += 1
            held = set(now)
    pb.stop(save=False)
    return nearest, far


def main():
    for easy in (False, True):
        tag = "Easy" if easy else "Normal"
        got = touch(easy, WHEEL, False)
        check(got == 0, f"{tag}: a Kilnback walking over a still hero is free ({got})")
        got = touch(easy, WHEEL, True)
        check(got == 1, f"{tag}: walking into one costs half a heart ({got})")
        got = touch(easy, WALL, False)
        check(got == 1, f"{tag}: a drill's marked charge costs a still hero half a heart ({got})")
        got, want = body(easy), (EASY if easy else NORMAL)[2]
        check(got == want, f"{tag}: the shut kiln costs {want} half-hearts ({got})")
        near, far = orbs(easy)
        check(near >= NEAR, f"{tag}: no orb starts within {NEAR} px of a hero under the kiln (nearest {near:.0f})")
        check(far > 0, f"{tag}: from further off it still comes ({far})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
