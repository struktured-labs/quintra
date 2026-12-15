#!/usr/bin/env python3
"""Puzzle-room spawn sources (#1280).

A locked puzzle room from stage 2 on may carry one or two crystal sources
that keep sending stage enemies until the puzzle is solved:

* stage 5: a source is placed on a 5x5 floor apron, telegraphs every body
  (a muzzle flash on the crystal), sends bodies tagged in x_frac, never
  lands one within 28 px of the hero on both axes, and keeps the alive
  count at the stage cap while the hero kills them;
* a source is its own tile (#1337): BGT_SPAWN_LIVE drawn from VRAM bank 1 in
  the door palette with the generated art, solid to the hero, untouched by a
  point-blank volley (a crystal would shatter), and its art comes back after
  the Pack overwrites it;
* solving the puzzle seals it to the walkable BGT_SPAWN_DORMANT (floor
  palette, bank 1), clears the state, and no further body arrives;
* stage 1 never has a source;
* a Trial already solved when the room is entered never has one.

Run: uv run --with pyboy python scripts/test_puzzle_spawner.py
"""
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_puzzles as tp  # noqa: E402
from quintra_vram import vram, vram_write  # noqa: E402
from test_will_max import SCREEN, press  # noqa: E402

ST = tp.addr("_puzzle_spawner_state")
CL = tp.addr("_puzzle_spawner_clock")
TAG = 0xA5
ENT_ENEMY, ENT_FX = 2, 4
SPR_FX_MUZZLE = 32
BGT_SPAWN_DORMANT, BGT_SPAWN_LIVE = 123, 124     # render/tiles.h
ATTR_LIVE, ATTR_DORMANT = 0x08 | 3, 0x08 | 0     # bank 1 | BGPAL_DOOR / FLOOR
ROOT = Path(__file__).resolve().parent.parent
SCREEN_ROOM = 5
VEIL = tp.addr("_palette_veil")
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


def art_bytes():
    """The 32 bytes of puzzle_spawner_art.inc (dormant, then live)."""
    text = (ROOT / "src/game/puzzle_spawner_art.inc").read_text()
    return bytes(int(v, 16) for v in re.findall(r"0x([0-9A-F]{2})", text.split("{", 1)[1]))


def tile_data(pb, tile):
    base = 0x8000 + tile * 16 if pb.memory[0xFF40] & 0x10 else 0x9000 + tile * 16
    return bytes(vram(pb, 1, base, base + 16))


def map_cells(pb, tile, attr):
    """BG map cells showing `tile` with attribute `attr` (palette + bank bits)."""
    base = 0x9C00 if pb.memory[0xFF40] & 0x08 else 0x9800
    tiles = vram(pb, 0, base, base + 0x400)
    attrs = vram(pb, 1, base, base + 0x400)
    return sum(1 for t, a in zip(tiles, attrs) if t == tile and (a & 0x0F) == attr)


def art_drawn(pb, tile, attr, n, label):
    art = art_bytes()
    want = art[:16] if tile == BGT_SPAWN_DORMANT else art[16:]
    assert tile_data(pb, tile) == want, f"{label}: bank-1 tile {tile} is not the source art"
    cells = map_cells(pb, tile, attr)
    assert cells >= n, f"{label}: {cells} map cell(s) draw tile {tile} with attr {attr:#x}, want {n}"


def set_tile(pb, x, y, t):
    if y < 17:
        if x < 20:
            pb.memory[tp.TM + y * 20 + x] = t
        else:
            pb.memory[EXT + y * 11 + x - 20] = t
    else:
        pb.memory[BOTTOM + (y - 17) * 31 + x] = t


def attr_tables():
    """Every C attribute source for room terrain names both source ids: the
    compact draw (room_render.c), the courts' table (tiles_area.c) and the
    slides' and crate repaint's (room.c attr_for_tile). One that forgets them
    draws the bank-0 tile of the same number."""
    want = {
        "src/game/room_render.c": ("case BGT_SPAWN_LIVE:", "case BGT_SPAWN_DORMANT:"),
        "src/render/tiles_area.c": ("[BGT_SPAWN_LIVE] = BGA_SPAWN_LIVE", "[BGT_SPAWN_DORMANT] = BGA_SPAWN_DORMANT"),
        "src/game/room.c": ("case BGT_SPAWN_LIVE:", "case BGT_SPAWN_DORMANT:"),
    }
    for f, needles in want.items():
        text = (ROOT / f).read_text()
        for n in needles:
            assert n in text, f"{f} has no {n!r}: the source would draw from bank 0"
    print("  attribute tables: compact, court and slide paths all name both ids")


def place(pb, x, y, facing):
    pb.memory[tp.PL + 2] = 14
    tp.put16(pb, tp.PL + 9, x)
    tp.put16(pb, tp.PL + 11, y)
    pb.memory[tp.PL + 13] = facing


def walk_into(pb, sx, sy):
    """Start 20 px west of the source on its row and hold right: how far east
    the hero's left edge got, relative to the source tile's left edge."""
    place(pb, sx * 8 - 20, sy * 8 - 8, 1)
    pb.button_press("right")
    for _ in range(40):
        pb.memory[tp.PL + 2] = 14
        pb.tick()
    pb.button_release("right")
    pb.tick()
    return (pb.memory[tp.PL + 9] | pb.memory[tp.PL + 10] << 8) - sx * 8


def volley(pb, sx, sy):
    """Point-blank attacks east into the source for 120 frames, holding right
    (the swing and the shots follow the pad, not the stored facing)."""
    place(pb, sx * 8 - 18, sy * 8 - 8, 1)
    pb.button_press("right")
    for _ in range(15):
        pb.memory[tp.PL + 2] = 14
        for slot, tagged, *_ in enemies(pb):
            if tagged:
                kill(pb, slot)
        pb.button_press("a")
        for _ in range(3):
            pb.tick()
        pb.button_release("a")
        for _ in range(5):
            pb.tick()
    pb.button_release("right")
    pb.tick()


def pack_round_trip(pb):
    press(pb, "start", held=4, released=40)
    assert pb.memory[SCREEN] != SCREEN_ROOM, "Pack did not open"
    press(pb, "start", held=4, released=40)
    for _ in range(240):
        if pb.memory[SCREEN] == SCREEN_ROOM and pb.memory[VEIL] == 0:
            break
        pb.tick()
    assert pb.memory[SCREEN] == SCREEN_ROOM and pb.memory[VEIL] == 0, "Pack did not close"


def live_stage5():
    pb = tp.load(5)
    try:
        src = sources(pb)
        assert src, f"stage 5 Trial has no source (state {pb.memory[ST]:#x})"
        assert pb.memory[tp.LOCKED] == 1
        for x, y in src:
            assert tile(pb, x, y) == BGT_SPAWN_LIVE, (x, y, tile(pb, x, y))
        art_drawn(pb, BGT_SPAWN_LIVE, ATTR_LIVE, len(src), "entry")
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

        # #1337: unkillable, solid, and its art survives the Pack.
        sx, sy = src[0]
        # Control: a crystal in the source's own cell shatters under the same
        # volley, so the volley below really reaches the tile.
        set_tile(pb, sx, sy, 22)                    # BGT_CRYSTAL
        volley(pb, sx, sy)
        assert tile(pb, sx, sy) != 22, "the control crystal survived the volley"
        set_tile(pb, sx, sy, BGT_SPAWN_LIVE)
        volley(pb, sx, sy)
        assert tile(pb, sx, sy) == BGT_SPAWN_LIVE, \
            f"a volley changed the source to tile {tile(pb, sx, sy)}"
        assert pb.memory[ST] >> 6 == len(src), "a volley ended the source"
        live_reach = walk_into(pb, sx, sy)
        assert live_reach <= -12, f"the hero walked into a live source ({live_reach})"
        for t in (BGT_SPAWN_DORMANT, BGT_SPAWN_LIVE):
            base = 0x8000 + t * 16 if pb.memory[0xFF40] & 0x10 else 0x9000 + t * 16
            vram_write(pb, 1, base, bytes(16))
        pack_round_trip(pb)
        art_drawn(pb, BGT_SPAWN_LIVE, ATTR_LIVE, len(src), "after the Pack")
        print(f"  stage 5: volley-proof, solid (reach {live_reach}), art back after the Pack")

        # Solve: the crystals crack, the state clears, nothing more comes.
        shot(pb, "before_solve")
        pb.memory[tp.LOCKED] = 0
        for _ in range(4):
            pb.tick()
        assert pb.memory[ST] == 0, f"state {pb.memory[ST]:#x} after solve"
        for x, y in src:
            assert tile(pb, x, y) == BGT_SPAWN_DORMANT, (x, y, tile(pb, x, y))
        art_drawn(pb, BGT_SPAWN_DORMANT, ATTR_DORMANT, len(src), "solved")
        dormant_reach = walk_into(pb, *src[0])
        assert dormant_reach >= live_reach + 8, \
            f"a dormant source is not walkable ({dormant_reach} vs live {live_reach})"
        for slot, *_ in enemies(pb):
            kill(pb, slot)
        for _ in range(1800):
            park(pb)
            pb.tick()
            assert not enemies(pb), "a body arrived after the solve"
            assert not muzzles(pb), "a telegraph after the solve"
        shot(pb, "after_solve")
        print(f"  stage 5 solved: dormant (reach {dormant_reach}), quiet for 1800 frames")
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


def art_fresh():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/gen_spawn_source_art.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    print("  art: puzzle_spawner_art.inc matches assets/spawn_source")


def main():
    art_fresh()
    attr_tables()
    live_stage5()
    stage1_quiet()
    solved_before_entry()
    print("test_puzzle_spawner: PASS")


if __name__ == "__main__":
    main()
