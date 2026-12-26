#!/usr/bin/env python3
"""The Will gauge fills by the pixel and makes a show of a banked tier (#1740).

The HUD lane used to be three on/off segments beside a still digit: a bank was
easy to miss. On the live ROM:
- the fill moves one pixel at a time and passes through 20 or more lengths
  (test_will_bar_linear.py holds it to the charge, #1814);
- a bank flashes the whole lane once on the next room tick and the digit
  blinks on after it; "A MAX" follows and does not cover it;
- a stored tier is alive: a glint crosses the fill and the digit hops, faster
  with every tier; with nothing stored the lane holds still;
- every tier 0..4 has its own fill colour;
- a lane that does not change uploads nothing, and a full tier-4 lane uploads
  at most two bar cells on any tick;
- in the Harkstone arena, whose body owns the lane's palette, a bank still
  flashes and never writes that palette;
- an Aegis (its charge pips share the bar's last tile) gives the lane back.

  QUINTRA_SHOT_DIR=dir python scripts/test_will_bar.py
"""
import os

from test_will_mastery_hud import (
    LANE, boot, expect, hold, quiet, tile,
)
from test_will_max import LEVEL_OFFSET, PLAYER, WILL_OFFSET, addr

BAR = (26, 27, 124)              # HUD_WILL_BAR_L, _M, _R
STEPS = 21
A_MAX = (84, 8, 87, 84, 66, 8)
CHARGE, LEVEL, OWNED = PLAYER + WILL_OFFSET, PLAYER + LEVEL_OFFSET, PLAYER + 44
SHOT_DIR = os.environ.get("QUINTRA_SHOT_DIR")


def check(label, ok, detail=""):
    assert ok, f"{label}: {detail}"
    print(f"[will-bar] ok   {label}{' ' + str(detail) if detail else ''}")


def cells(pb):
    """The bar as 24 columns of (row 0, row 3) colours, or None when the lane
    is showing something else."""
    if tuple(pb.memory[0, LANE + 1 + i] for i in range(3)) != BAR:
        return None
    out = []
    for t in BAR:
        rows = [pb.memory[0, 0x9000 + t * 16 + k] for k in (0, 1, 6, 7)]
        for bit in range(7, -1, -1):
            px = [r >> bit & 1 for r in rows]
            out.append((px[0] | px[1] << 1, px[2] | px[3] << 1))
    return out


def solid(pb):
    # Beside a boss that wears palette 5 the block is gold, colour 2 (#1842).
    c, ink = cells(pb), 2 if pb.memory[addr("_hud_lent")] & 1 else 1
    return bool(c) and all(col == (ink, ink) for col in c[:23])


def fill(pb):
    """Lit pixels: up to the last column that is not trough (color 2 or 0)."""
    c = cells(pb)
    lit = [x for x in range(1, STEPS + 1) if c[x][1] in (1, 3)]
    return max(lit, default=0)


def glint(pb):
    """Columns of glint: frame colour strictly inside the fill."""
    c = cells(pb)
    if c is None or solid(pb):
        return ()
    end = fill(pb)
    return tuple(x for x in range(1, end) if c[x][1] == 1)


def pinned(pb, charge, frames, each=None):
    for _ in range(frames):
        pb.memory[CHARGE] = charge
        hold(pb)
        if each:
            each()


def lane_test(pb):
    quiet(pb)
    pinned(pb, 0, 90)
    check("the lane is one composed bar", cells(pb) is not None,
          [pb.memory[0, LANE + i] for i in range(4)])
    seen = [fill(pb)]
    for _ in range(1200):            # the game's own charge, A released
        hold(pb)
        if pb.memory[LEVEL]:
            break
        seen.append(fill(pb))
    jumps = [b - a for a, b in zip(seen, seen[1:])]
    check("the fill climbs a pixel at a time",
          set(jumps) == {0, 1} and len(set(seen)) >= 20 and seen[0] == 0,
          f"{len(set(seen))} lengths, 0 to {seen[-1]}, steps {set(jumps)}")

    # A bank: one short of the tier, A released.
    pb.memory[LEVEL] = 0
    pinned(pb, 0, 200)
    pb.memory[CHARGE] = 89
    at = None
    trace, digit = [], []
    for frame in range(200):
        hold(pb)
        if at is None and pb.memory[LEVEL] == 1:
            at = frame
        if at is not None:
            words = tuple(pb.memory[0, LANE - 2 + i] for i in range(6))
            trace.append("hint" if words == A_MAX else
                         "solid" if solid(pb) else "bar")
            digit.append(tile(pb) == expect(1, pb.memory[PLAYER + 49],
                                            "invert"))
            if trace[-1] == "solid":
                assert tile(pb) == expect(1, pb.memory[PLAYER + 49],
                                          "invert"), "the digit did not flash"
        if len(trace) >= 60:
            break
    assert at is not None, "the tier did not bank"
    runs = [trace[0]] + [b for a, b in zip(trace, trace[1:]) if a != b]
    blinks = sum(b and not a for a, b in zip([False] + digit, digit))
    check("a bank flashes the lane at once", "solid" in trace[:8]
          and runs.count("solid") == 1 and trace.count("solid") >= 6
          and blinks >= 4, f"solid at +{trace.index('solid')} for "
          f"{trace.count('solid')} frames, {blinks} digit blinks")
    check("A MAX follows the blinks", "hint" in trace and
          max(i for i, d in enumerate(digit) if d)
          < trace.index("hint"), f"at +{trace.index('hint')}")


def ready_test(pb):
    colours, hops = [], []
    bar_calls = []
    entry = addr("_hud_will_bar")
    pb.hook_register(entry >> 16, entry & 0xFFFF,
                     lambda _: bar_calls.append(1), None)
    shadow = addr("_palette_bg_shadow") + 5 * 8 + 6
    for tier in range(5):
        pb.memory[OWNED] = 7
        pb.memory[LEVEL] = tier
        # Mid-pixel: the game adds a point or two between pokes.
        charge = 58 if tier else 57
        pinned(pb, charge, 260)      # past the strobe and any notice
        colours.append(pb.memory[shadow] | pb.memory[shadow + 1] << 8)
        bar_calls.clear()
        tiles, glints, worst = [], set(), 0
        last = None
        for _ in range(192):
            pinned(pb, charge, 1)
            tiles.append(tile(pb))
            glints.update(glint(pb))
            now = [bytes(pb.memory[0, 0x9000 + t * 16 + i] for i in range(16))
                   for t in BAR]
            if last:
                worst = max(worst, sum(a != b for a, b in zip(last, now)))
            last = now
        hops.append(sum(a != b for a, b in zip(tiles, tiles[1:])))
        if tier == 0:
            check("an unstored, unmoving lane uploads nothing",
                  not bar_calls and not glints and hops[0] == 0,
                  f"{len(bar_calls)} draws, {hops[0]} digit changes")
        else:
            check(f"tier {tier} glints and hops", len(glints) >= 4
                  and hops[-1] and worst <= 2,
                  f"{len(glints)} columns, {hops[-1]} hops, at most {worst} "
                  "cells a frame")
        if SHOT_DIR:
            os.makedirs(SHOT_DIR, exist_ok=True)
            pb.screen.image.resize((640, 576), 0).save(
                os.path.join(SHOT_DIR, f"will-bar-{tier}.png"))
    check("the digit hops faster up the tiers",
          hops[1] < hops[2] <= hops[3] < hops[4], hops)
    check("five tiers, five fill colours", len(set(colours)) == 5,
          [hex(c) for c in colours])


def aegis_test(pb):
    from test_powerups import AEGIS, drop_capsule
    pid, ticks, hits, notice = map(addr, (
        "_powerup_id", "_powerup_ticks", "_powerup_aegis_hits",
        "_hud_notice_ticks"))
    pb.memory[LEVEL] = 0
    pinned(pb, 57, 60)
    for charges, row in ((3, 0xDB), (3, 0xDB), (2, 0xD8)):
        drop_capsule(pb, PLAYER, addr("_entities"), AEGIS)
        for _ in range(900):
            pinned(pb, 57, 1)
            if pb.memory[pid] == AEGIS and not pb.memory[notice]:
                break
        pb.memory[hits] = charges
        pinned(pb, 57, 10)
        got = pb.memory[0, 0x9000 + 124 * 16 + 4]
        check(f"an Aegis shows its {charges} charges", got == row, hex(got))
        pb.memory[ticks], pb.memory[ticks + 1] = 1, 0
        for _ in range(900):
            pinned(pb, 57, 1)
            if not pb.memory[pid] and not pb.memory[notice]:
                break
        pinned(pb, 57, 60)
        check("the bar takes its last cell back", cells(pb) is not None
              and cells(pb)[22] == (0, 1) and fill(pb) == 13, fill(pb))


def arena_test():
    from test_boss_identity import enter_boss
    pb, _ = enter_boss(0, keep_open=True)
    try:
        shadow = addr("_palette_bg_shadow") + 5 * 8
        pinned(pb, 0, 200)
        body = set()
        flashes = 0
        notice = addr("_hud_notice_ticks")
        words = []
        load = addr("_palette_bg_load")
        slots = []
        pb.hook_register(load >> 16, load & 0xFFFF, lambda _: slots.append(
            pb.register_file.A), None)
        pb.memory[LEVEL], pb.memory[OWNED] = 1, 7   # no A MAX notice here
        pinned(pb, 0, 60)
        lane = {(24 | 8 << 5 | 31 << 10), (31 | 10 << 5 | 25 << 10),
                (31 | 15 << 5 | 3 << 10)}
        pb.memory[CHARGE] = 119
        for _ in range(80):
            hold(pb)
            flashes += solid(pb)
            body.add(pb.memory[shadow + 6] | pb.memory[shadow + 7] << 8)
            words.append(pb.memory[notice])
        assert pb.memory[LEVEL] == 2, "the tier did not bank in the arena"
        check("a bank flashes in a BG-Colossus arena", flashes >= 6, flashes)
        check("and leaves the body's palette alone", not body & lane
              and 5 in slots and not any(words), [hex(c) for c in body])
    finally:
        pb.stop(save=False)


def main():
    pb = boot(0, maxwill=1)
    try:
        lane_test(pb)
        ready_test(pb)
        aegis_test(pb)
    finally:
        pb.stop(save=False)
    arena_test()
    print("[will-bar] PASS the gauge fills by the pixel, a bank flashes it, "
          "and a stored tier keeps it moving")


if __name__ == "__main__":
    main()
