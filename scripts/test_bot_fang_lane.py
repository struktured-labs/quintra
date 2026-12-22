#!/usr/bin/env python3
"""#1513: the balance bot's firing-lane test knows where a Fang Stab lands.

fold_star_shot_lane decides when the no-damage recovery has found a lane and
may strike. It modelled every weapon as a shot covering [+2, +9) across the
lane. Wolfkin's Fang Stab places 8 px segments at the body edge +4
(wolfkin_sword.c body_edge_x/y, spawn_seg hitbox 0x88), so it covers
[+4, +12); combat.c SHOT_MISSES is a strict box test. A hero 3 px below a
Rope's 6 px box was a lane to the old model and a 1 px miss on the cartridge:
hold 1 stabbed under a Rope for 3,400 frames in stage-1 room 29.

Lifts fold_star_shot_lane out of scripts/quintra_balance_bot.lua under lupa
and checks every cross-axis offset from -20 to +20 px, both axes, both sides:
with FANG_LANE the test calls a lane exactly when the cartridge's stab would
overlap a 6 px enemy box; without it the shot model is unchanged.
"""
from __future__ import annotations

from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 16, 32, 64, 128
ENEMY_BOX = 6          # a Rope's hitbox (0x66); the lane test assumes 6


def chunk(start, end):
    a = BOT.index(start)
    return BOT[a:BOT.index(end, a)]


def overlaps(lo, hi, e):
    """combat.c SHOT_MISSES negated, on one axis: [lo, hi) against [e, e+6)."""
    return hi > e and e + ENEMY_BOX > lo


def main():
    assert 'FANG_LANE = CLASS == 0 and held_style == "claw"' in BOT, \
        "the frame loop must set FANG_LANE from the held weapon"
    lua = LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    g.KEY_RIGHT, g.KEY_LEFT, g.KEY_UP, g.KEY_DOWN = KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN
    lua.execute("function projectile_lane_clear() return true end")
    lua.execute(chunk("FANG_LANE = false", "-- #603: the recovery routes"))
    ex, ey, gap = 120, 100, 30
    checked = 0
    for fang, (lo, hi) in ((True, (4, 12)), (False, (2, 9))):
        g.FANG_LANE = fang
        for off in range(-20, 21):
            # Horizontal lanes: the hero beside the enemy, `off` px down.
            py = ey + off
            for px, want in ((ex - gap, KEY_RIGHT), (ex + gap, KEY_LEFT)):
                hit = overlaps(py + lo, py + hi, ey)
                got = g.fold_star_shot_lane(px, py, ex, ey, 64)
                assert (got == want) if hit else got is None, (
                    f"fang={fang} hero y {py} vs enemy y {ey}: lane {got}, cartridge hit {hit}")
                checked += 1
            # Vertical lanes: the hero above or below, `off` px across.
            px = ex + off
            for py, want in ((ey - gap, KEY_DOWN), (ey + gap, KEY_UP)):
                hit = overlaps(px + lo, px + hi, ex)
                got = g.fold_star_shot_lane(px, py, ex, ey, 64)
                assert (got == want) if hit else got is None, (
                    f"fang={fang} hero x {px} vs enemy x {ex}: lane {got}, cartridge hit {hit}")
                checked += 1
    # The stall: hero 3 px below the Rope. The old model fired; the stab misses.
    g.FANG_LANE = False
    assert g.fold_star_shot_lane(137, 185, 111, 182, 64) == KEY_LEFT
    g.FANG_LANE = True
    assert g.fold_star_shot_lane(137, 185, 111, 182, 64) is None
    assert g.fold_star_shot_lane(137, 181, 111, 182, 64) == KEY_LEFT
    print(f"[bot-fang-lane] PASS: {checked} lanes match the cartridge's stab and shot boxes; "
          "the hold-1 Rope pose (3 px below) is no longer a Fang lane")


if __name__ == "__main__":
    main()
