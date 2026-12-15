#!/usr/bin/env python3
"""Puzzle-room spawn sources (#1280).

A locked puzzle room from stage 2 on may carry one or two crystal sources
that keep sending stage enemies until the puzzle is solved:

* stage 5: a source is placed on a 5x5 floor apron, telegraphs every body
  (a muzzle flash on the crystal), sends bodies tagged in x_frac, never
  lands one within 28 px of the hero on both axes, and keeps the alive
  count at the stage cap while the hero kills them;
* solving the puzzle turns the crystal to rubble, clears the state, and no
  further body arrives;
* stage 1 never has a source;
* a Trial already solved when the room is entered never has one.

Run: uv run --with pyboy python scripts/test_puzzle_spawner.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_puzzles as tp  # noqa: E402

ST = tp.addr("_puzzle_spawner_state")
CL = tp.addr("_puzzle_spawner_clock")
TAG = 0xA5
ENT_ENEMY, ENT_FX = 2, 4
SPR_FX_MUZZLE = 32
BGT_CRYSTAL, BGT_RUBBLE = 22, 23
CAP = (0, 2, 2, 3, 3, 3, 3, 4, 4)       # stat_curve.h SPAWNER_CAP
# puzzle_spawner.c site_x / site_y: one screen, then a 31x31 court (outer
# strips, each apron touching a cardinal lane).
SITES = (
    ((3, 3), (16, 3), (3, 13), (16, 13), (6, 4), (13, 4), (6, 12), (13, 12)),
    ((24, 6), (12, 22), (27, 11), (7, 26), (24, 11), (12, 26), (27, 6), (7, 22)),
)
COUNT = tp.addr("_entity_enemy_count")
EXT = tp.addr("_room_world_extension")       # rows 0..16, columns 20..30
BOTTOM = tp.addr("_room_world_bottom")       # rows 17..30, 31 columns
HERO = (10, 9)                          # the room's centre, in tiles
SHOTS = os.environ.get("QUINTRA_SPAWNER_SHOTS")


def sources(pb):
    st = pb.memory[ST]
    table = SITES[pb.memory[tp.WORLD_W] == 248]
    return [table[c] for c in (st & 7, (st >> 3) & 7)[:st >> 6]]


def tile(pb, x, y):
    if y < 17:
        return pb.memory[tp.TM + y * 20 + x] if x < 20 \
            else pb.memory[EXT + y * 11 + x - 20]
    return pb.memory[BOTTOM + (y - 17) * 31 + x]


def hero_px(pb):
    return (pb.memory[tp.PL + 9] | pb.memory[tp.PL + 10] << 8,
            pb.memory[tp.PL + 11] | pb.memory[tp.PL + 12] << 8)


def enemies(pb):
    out = []
    for i in range(32):
        ep = tp.EN + i * 28
        if pb.memory[ep] == ENT_ENEMY and pb.memory[ep + 1] & 1 \
                and pb.memory[ep + 19] != 0xB7:
            x = pb.memory[ep + 3] | pb.memory[ep + 4] << 8
            y = pb.memory[ep + 7] | pb.memory[ep + 8] << 8
            out.append((i, pb.memory[ep + 2] == TAG, x, y))
    return out


def muzzles(pb):
    out = []
    for i in range(32):
        ep = tp.EN + i * 28
        if pb.memory[ep] == ENT_FX and pb.memory[ep + 12] == SPR_FX_MUZZLE:
            out.append((pb.memory[ep + 3] | pb.memory[ep + 4] << 8,
                        pb.memory[ep + 7] | pb.memory[ep + 8] << 8))
    return out


def park(pb):
    pb.memory[tp.PL + 2] = 14
    tp.put16(pb, tp.PL + 9, HERO[0] * 8 - 8)
    tp.put16(pb, tp.PL + 11, HERO[1] * 8 - 12)


def sync_count(pb):
    """Zeroing slots by hand skips entity_kill, so recount the live bodies
    (the source refuses at 10, as the Cantor does)."""
    pb.memory[COUNT] = sum(
        1 for i in range(32)
        if pb.memory[tp.EN + i * 28] == ENT_ENEMY
        and pb.memory[tp.EN + i * 28 + 1] & 1)


def kill(pb, slot):
    ep = tp.EN + slot * 28
    pb.memory[ep] = pb.memory[ep + 1] = 0
    sync_count(pb)


def shot(pb, name):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        pb.screen.image.save(Path(SHOTS) / f"{name}.png")


def live_stage5():
    pb = tp.load(5)
    try:
        src = sources(pb)
        assert src, f"stage 5 Trial has no source (state {pb.memory[ST]:#x})"
        assert pb.memory[tp.LOCKED] == 1
        for x, y in src:
            assert tile(pb, x, y) == BGT_CRYSTAL, (x, y, tile(pb, x, y))
        for slot, *_ in enemies(pb):   # the room's guards (not tp's
            kill(pb, slot)             # clear, which mutes the source)
        sync_count(pb)
        park(pb)
        cap = CAP[4]
        seen, told, peak, frame = set(), 0, 0, 0
        sent = []
        while frame < 3600 and len(sent) < 6:
            park(pb)
            pb.tick()
            frame += 1
            if muzzles(pb):
                told = frame
            live = enemies(pb)
            peak = max(peak, len(live))
            hx, hy = hero_px(pb)
            for slot, tagged, x, y in live:
                if not tagged or slot in seen:
                    continue
                seen.add(slot)
                assert told and frame - told <= 60, \
                    f"body {slot} at frame {frame} was not told (last {told})"
                assert abs(x - hx) >= 28 or abs(y - hy) >= 28, \
                    f"body {slot} landed on the hero: {(x, y)} vs {(hx, hy)}"
                near = min(max(abs(x - sx * 8), abs(y - sy * 8)) for sx, sy in src)
                assert near <= 16, f"body {slot} far from its crystal {x, y}"
                sent.append(frame)
                if len(sent) == 1:
                    shot(pb, "before_solve_first_body")
            # The hero kills the oldest body once the room is at the cap, so
            # the source has to keep the room topped up.
            if len(live) >= cap:
                kill(pb, live[0][0])
                seen.discard(live[0][0])
        assert len(sent) >= 6, f"only {len(sent)} bodies in {frame} frames: {sent}"
        assert peak <= cap, f"{peak} alive over the cap {cap}"
        print(f"  stage 5: {len(src)} source(s), bodies at {sent}, peak {peak}")

        # Solve: the crystals crack, the state clears, nothing more comes.
        shot(pb, "before_solve")
        pb.memory[tp.LOCKED] = 0
        for _ in range(4):
            pb.tick()
        assert pb.memory[ST] == 0, f"state {pb.memory[ST]:#x} after solve"
        for x, y in src:
            assert tile(pb, x, y) == BGT_RUBBLE, (x, y, tile(pb, x, y))
        for slot, *_ in enemies(pb):
            kill(pb, slot)
        for _ in range(1800):
            park(pb)
            pb.tick()
            assert not enemies(pb), "a body arrived after the solve"
            assert not muzzles(pb), "a telegraph after the solve"
        shot(pb, "after_solve")
        print("  stage 5 solved: rubble, quiet for 1800 frames")
    finally:
        pb.stop(save=False)


def stage1_quiet():
    pb = tp.load(1)
    try:
        assert pb.memory[ST] == 0, f"stage 1 state {pb.memory[ST]:#x}"
        print("  stage 1: no source")
    finally:
        pb.stop(save=False)


def solved_before_entry():
    def solve(pb):
        pb.memory[tp.RS + 27] |= 1          # RUN_TRIAL_BIT
    pb = tp.load(5, before_cross=solve)
    try:
        assert pb.memory[tp.LOCKED] == 0, "pre-solved Trial is still locked"
        assert pb.memory[ST] == 0, f"pre-solved state {pb.memory[ST]:#x}"
        for _ in range(600):
            pb.tick()
            assert not [e for e in enemies(pb) if e[1]], "pre-solved spawn"
        print("  stage 5 pre-solved: no source")
    finally:
        pb.stop(save=False)


def main():
    live_stage5()
    stage1_quiet()
    solved_before_entry()
    print("test_puzzle_spawner: PASS")


if __name__ == "__main__":
    main()
