#!/usr/bin/env python3
"""The Sun Golem's fists warn before they hurt (#1874).

A sweep used to appear at the arena's edge on the hero's row, hurting from its
first tick, sometimes off screen. A slam hurt from 12 px up, so a hero standing
above the spot it lands on was hit by the fist passing through.

Live ROM, Normal and Easy, a fist from each side, the hero beside the fist, in
the open and at the far wall:

  * a sweep holds still first for SG_SWEEP_TELL ticks (more on Easy), on
    screen, on one row, trembling, and touching it costs nothing;
  * then it slides, and a hero who stayed is hit;
  * a hero who takes 21 ticks to react and walks at the slowest hero's pace
    is off its row in time, from right beside it too;
  * a slam costs nothing above the spot it lands on, and hurts on the spot;
  * beside his upper body, on both sides and up to the ceiling, a hero who
    stays is hit by a slam (#1879: no fist used to reach there). The fist
    holds still in full view first (it trembles in front of the gold wall at
    the top, where it would be lost), never lands on the body, and one whose
    sweep is due slams too: a sweep would cross his own chest;
  * one fist sweeps at a time, though two come due together: a pair on the
    hero's row hid the bullets around the hero for the whole hold;
  * never more than 10 sprites on a line.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_golem_sweep_warning.py
"""
import re

from test_boss_identity import PL, addr, enter_boss, put16
from test_golem_fists import CAMERA, DROP, IFRAMES, LANDED, REST, SCRATCH, SS, SUN, SWEEP, TRACK, fist
from test_huge_golem import GH_W, oam_line_max
from test_sun_golem import PLAYER_HP, ROOT, calm, run, to_act, until

SUN_H = (ROOT / "src/game/sun_golem.h").read_text()
VOLLEY = addr("_entities")
LEANS = 66                     # x of a hero against the shut body, whose own touch hurts
REACT, PACE = 21, 0.8          # ticks to react; px a tick, the slowest hero


def num(name):
    m = re.search(rf"#define {name} +(\d+)", SUN_H)
    return int(m[1]) if m else 0


def arm(pb, k, sweep):
    """Fist k attacks next; the others wait."""
    for i in range(pb.memory[SUN + SS["FISTS"]]):
        at = SCRATCH + i * 5 if i < 2 else SUN + SS["FIST2"] + (i - 2) * 5
        pb.memory[at + 3] = REST | (0x80 if sweep else 0)
        pb.memory[at + 4] = 1 if i == k else 250


def only_fists(pb):
    """No shot, idol, meteor or Judgment: whatever hurts is a fist."""
    calm(pb)
    for i in range(32):
        e = VOLLEY + i * 28
        if pb.memory[e] == 1 and not pb.memory[e + 1] & 0x10:
            pb.memory[e] = pb.memory[e + 1] = 0
    for i in range(2):
        pb.memory[SUN + IDOL + i] = 0


IDOL = int(re.search(r"#define SS_IDOL +(\d+)", (ROOT / "src/game/sun_golem.c").read_text())[1])


def bare(pb, x, y):
    """The hero at sprite top-left (x, y), full health, no safety time."""
    put16(pb, PL + 9, x)
    put16(pb, PL + 11, int(y))
    pb.memory[PLAYER_HP], pb.memory[IFRAMES] = 8, 0


def sweep(pb, k, x, y, walker):
    """One sweep at a hero at (x, y). Returns (ticks held, ticks of the hold it
    was off screen, rows seen, heights seen, HP lost in the hold, after it)."""
    m = pb.memory

    def ready(pb):
        only_fists(pb)
        put16(pb, PL + 9, x)
        put16(pb, PL + 11, y)
    assert until(pb, lambda: all(fist(pb, i)[3] & 0x7F == REST for i in (0, 1)), 700, ready)
    run(pb, 30, ready)                        # the camera settles
    arm(pb, k, True)
    assert until(pb, lambda: fist(pb, k)[3] & 0x7F == SWEEP, 12, ready), "no sweep"
    held = hidden = early = late = line = 0
    rows, heights, at, ticks = set(), set(), float(y), 0
    for _ in range(260):
        fx, fy, fh, fs, ft = fist(pb, k)
        if fs & 0x7F != SWEEP:
            break
        ticks += 1
        if walker and ticks > REACT:
            # Off the row by the shorter free way.
            at += PACE if fy + 7 <= 118 else -PACE
            at = max(fy - 14.0, min(at, fy + 9.0))
        if ft:
            held += 1
            rows.add(fy)
            heights.add(fh)
            hidden += not 0 <= fx - m[CAMERA] <= 144
        only_fists(pb)
        bare(pb, x, at)
        pb.tick()
        line = max(line, oam_line_max(pb))
        lost = 8 - m[PLAYER_HP]
        if fist(pb, k)[4]:
            early = max(early, lost)
        else:
            late = max(late, lost)
    assert line <= 10, f"{line} sprites on a line"
    return held, hidden, rows, heights, early, late


def slam(pb, x, y, above):
    """HP lost to one slam by a hero who, once the fist holds still, stands
    `above` px higher than where it lands."""
    m = pb.memory

    def ready(pb):
        only_fists(pb)
        put16(pb, PL + 9, x)
        put16(pb, PL + 11, y)
    assert until(pb, lambda: all(fist(pb, i)[3] & 0x7F == REST for i in (0, 1)), 700, ready)
    arm(pb, 0, False)
    assert until(pb, lambda: fist(pb, 0)[3] & 0x7F == TRACK, 12, ready), "no slam"
    assert until(pb, lambda: fist(pb, 0)[4] <= 20, 90, ready)
    lost, seen = 0, set()
    for _ in range(90):
        fx, fy, _fh, fs, _ft = fist(pb, 0)
        seen.add(fs & 0x7F)
        if fs & 0x7F not in (TRACK, DROP, LANDED):
            break
        only_fists(pb)
        bare(pb, fx, fy - above)
        pb.tick()
        lost = max(lost, 8 - m[PLAYER_HP])
    assert LANDED in seen, "the fist never landed"
    return lost


def pair(pb):
    """Both first fists due to sweep at once: (most sweeping together, fists
    that swept)."""
    def ready(pb):
        only_fists(pb)
        put16(pb, PL + 9, 104)
        put16(pb, PL + 11, 96)
    assert until(pb, lambda: all(fist(pb, i)[3] & 0x7F == REST for i in (0, 1)), 700, ready)
    arm(pb, 0, True)
    pb.memory[SCRATCH + 5 + 4] = 1
    most, swept = 0, set()
    for _ in range(400):
        now = {i for i in (0, 1) if fist(pb, i)[3] & 0x7F == SWEEP}
        most, swept = max(most, len(now)), swept | now
        ready(pb)
        pb.tick()
    return most, len(swept)


def beside(pb, k, x, y, due):
    """Fist k's attack on a hero who stays at (x, y) beside the body: (HP lost
    in the tell, HP lost, ticks held still out of view, landed on the body,
    px from the hero's row where it landed, swept, heights it held at)."""
    m = pb.memory

    def ready(pb):
        only_fists(pb)
        put16(pb, PL + 9, x)
        put16(pb, PL + 11, y)
    assert until(pb, lambda: all(fist(pb, i)[3] & 0x7F == REST for i in (0, 1)), 700, ready)
    run(pb, 30, ready)
    arm(pb, k, due)
    assert until(pb, lambda: fist(pb, k)[3] & 0x7F != REST, 12, ready), "no attack"
    early = lost = unseen = 0
    on_body = swept = False
    off, heights = 99, set()
    for _ in range(140):
        fx, fy, fh, fs, ft = fist(pb, k)
        state = fs & 0x7F
        if state not in (TRACK, DROP, LANDED, SWEEP):
            break
        swept |= state == SWEEP
        if state == TRACK and ft <= num("SG_FIST_TELL"):
            unseen += fy < fh or not 0 <= fx - m[CAMERA] <= 144
            heights.add(fh)
        if state == LANDED:
            left = m[SCRATCH + 15] * 8
            on_body |= fx + 16 > left and fx < left + GH_W * 8 and fy < 56
            off = abs(fy - y)
        ready(pb)
        if x != LEANS:
            bare(pb, x, y)
        pb.tick()
        lost = max(lost, 8 - m[PLAYER_HP])
        if fist(pb, k)[3] & 0x7F == TRACK:
            early = lost
    return early, lost, unseen, on_body, off, swept, len(heights)


def main():
    bad = 0

    def check(ok, what):
        nonlocal bad
        bad += not ok
        print(f"[golem-sweep] {'PASS' if ok else 'FAIL'} {what}", flush=True)

    for easy in (False, True):
        tag = "Easy" if easy else "Normal"
        want = num("SG_SWEEP_TELL_EASY" if easy else "SG_SWEEP_TELL")
        pb, boss = enter_boss(6, keep_open=True, easy=easy)
        run(pb, 20, only_fists)
        to_act(pb, boss, 1)
        until(pb, lambda: not pb.memory[boss + 5], 200, only_fists)
        for k, side in ((0, "left"), (1, "right")):
            # Beside the fist, mid-arena, and as far from it as the arena goes.
            for x, y, where in ((10 if k == 0 else 198, 90, "beside it"), (104, 90, "in the open"),
                                (198 if k == 0 else 10, 112, "at the far wall")):
                held, hidden, rows, heights, early, late = sweep(pb, k, x, y, False)
                name = f"{tag}, {side} fist, hero {where}"
                check(want and held >= want - 2 and not hidden and len(rows) == 1 and len(heights) == 2,
                      f"{name}: holds still {held} frames for {want}, {hidden} of them off screen, "
                      f"{len(rows)} row, {len(heights)} heights")
                check(not early and late, f"{name}: costs {early} while it holds, {late} once it slides")
                _, _, _, _, early, late = sweep(pb, k, x, y, True)
                check(not early and not late, f"{name}: a slow walker loses {early + late}")
        for k, x, y in ((0, 61, 21), (0, 61, 2), (0, LEANS, 45), (1, 146, 21), (1, 146, 45), (0, 20, 30)):
            for due in (False, True):
                early, lost, unseen, on_body, off, swept, heights = beside(pb, k, x, y, due)
                fair = x == LEANS or lost and not early
                trembles = heights == (2 if y < 32 else 1)
                check(fair and trembles and off <= 8 and not unseen and not on_body and not swept,
                      f"{tag}, hero stays at ({x}, {y}), {'sweep' if due else 'slam'} due: loses {lost}, "
                      f"{early} in the tell, {unseen} ticks of it out of view, lands {off} px off their row, {heights} height(s)"
                      f"{', ON THE BODY' if on_body else ''}{', SWEPT' if swept else ''}")
        most, swept = pair(pb)
        check(most == 1 and swept == 2, f"{tag}: {most} sweep at a time, {swept} of 2 fists swept")
        costs = {up: slam(pb, 60, 100, up) for up in (18, 14, 12, 0)}
        check(costs[0] > 0 and not any(costs[up] for up in (18, 14, 12)),
              f"{tag}, slam: HP lost by px above where it lands {costs}")
        pb.stop(save=False)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
