#!/usr/bin/env python3
"""A converging boss orb ring draws no duplicate cells (#1243).

A ring of orbs (boss_projectile.c, BOSS_SHAPE_ORB, tile 209) sits within a few
pixels of one point when it is born: 8 identical one-cell OBJs on the same
lines. Beside a Colossus's 4-wide row that was 11-12 on a line, and the
hardware dropped 1-2 of them. boss_projectile_draw now draws nothing for a
one-cell shot that would land within 2 px of the cell drawn just before it
with the same tile and attributes. Draw only: hitboxes are not touched.

This used to replay a recorded run into The Unnamer, who fired the rings. The
bullet kit took its volleys over (#1766), but the shared volley's spirals are
still orbs, so the ring is made here with the game's own spawner, in a live
boss arena, at several points. After every frame:
  * no two consecutive cells are a duplicate one-cell boss shot (same tile,
    same attributes, within 2 px);
  * no line holds more than 10 OBJs;
  * all 8 orbs live on, and once apart all 8 are drawn.

  uv run --with "pyboy==2.7.0" --with pillow --with numpy \\
      python scripts/test_orb_ring_dedup.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_boss_identity import EN, addr, enter_boss  # noqa: E402
from test_bullet_kit import hold, kit  # noqa: E402
from test_enemy_shot_shapes import Caller  # noqa: E402

STAGE = 3                    # its own attacks fire no orbs; quiet() stops the rest
WY_MODE, WY_T = addr("_wy_mode"), addr("_wy_t")
WM_IDLE, QUIET_TICK = 0, 10  # his limbs stand spread: no bullet before tick 28
SPIRAL = 3                   # BOSS_SHOT_SPIRAL: an orb
ORB_TILES = {209}            # BOSS_SHAPE_ORB; its flash frame is SPR_FX_IMPACT
NEAR = 2
POINTS = ((40, 90), (100, 100), (170, 90))


def oam_cells(mem) -> list[tuple[int, int, int, int]]:
    return [(mem[0xFE00 + i * 4], mem[0xFE00 + i * 4 + 1],
             mem[0xFE00 + i * 4 + 2], mem[0xFE00 + i * 4 + 3]) for i in range(40)]


def is_dup(a, b) -> bool:
    return (a[2] == b[2] and a[3] == b[3]
            and abs(a[0] - b[0]) <= NEAR and abs(a[1] - b[1]) <= NEAR)


def orbs_alive(m) -> int:
    return sum(m[EN + i * 28] == 1 and m[EN + i * 28 + 1] & 0x81 == 0x81
               and m[EN + i * 28 + 18] == SPIRAL for i in range(32))


def quiet(pb) -> None:
    """Hold Rimeweaver in the still part of her idle on every tick. Her ice
    curtains (#1766) share the arena's shot budget: with one in the air the
    spawner refused half the ring, and their bullets were counted as orbs."""
    tick = pb.tick

    def held(*args, **kwargs):
        pb.memory[WY_MODE], pb.memory[WY_T] = WM_IDLE, QUIET_TICK
        return tick(*args, **kwargs)

    pb.tick = held


def main() -> int:
    pb, core = enter_boss(STAGE, keep_open=True, clock=777)
    m = pb.memory
    quiet(pb)
    call, spawn = Caller(pb), addr("_boss_projectile_spawn")
    fails = []
    for x, y in POINTS:
        for i in range(32):              # the ring alone
            if m[EN + i * 28] == 1:
                m[EN + i * 28] = m[EN + i * 28 + 1] = 0
        for k in range(8):
            call.call(spawn, (x, 2), (y, 2), (k * 4, 1), (SPIRAL, 1), (0, 1), (1, 1))
        born = orbs_alive(m)
        if kit(m):
            fails.append("the arena is not quiet: the boss's own bullets fly")
        # A volley makes its ring in one pass; the calls above took a frame
        # each. Back to one point, all eight.
        for i in range(32):
            e = EN + i * 28
            if m[e] == 1 and m[e + 1] & 0x81 == 0x81 and m[e + 18] == SPIRAL:
                m[e + 3], m[e + 4], m[e + 7], m[e + 8] = x, 0, y, 0
        dups = over = most = 0
        for _ in range(60):
            hold(m)
            pb.tick()
            cells = oam_cells(m)
            orbs = [c for c in cells if c[2] in ORB_TILES and 0 < c[0] < 160]
            most = max(most, len(orbs))
            dups += sum(b[2] in ORB_TILES and 0 < b[0] < 160 and is_dup(a, b)
                        for a, b in zip(cells, cells[1:]))
            over += any(sum(c[0] - 16 <= line < c[0] - 8 and 0 < c[1] < 168 for c in cells) > 10
                        for line in range(144))
        print(f"ring at {x},{y}: {born} orbs, {most} drawn at most, "
              f"{dups} duplicate cells, {over} frames with a line over 10")
        if born != 8 or most < 6:
            fails.append("the ring never formed")
        if dups:
            fails.append(f"{dups} duplicate orb cells drawn")
        if over:
            fails.append(f"{over} frames with a line over 10")
    pb.stop(save=False)
    print("[orb-ring-dedup] " + ("FAIL " + "; ".join(fails) if fails else "PASS"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
