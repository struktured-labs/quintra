#!/usr/bin/env python3
"""A Director wave never spawns inside the Dungeon Law wall (#1098).

spawn_wave (dungeon_director.c) places reinforcements on nine fixed tile
sites. Procgen carves them before population, but the Dungeon Law's wall is
laid afterwards and moves with the law state: site 1, (26, 25), is crystal
(Prism) or pillar (Stone) in law state 1 (lane5's QA sweep, seed 0x5EEDBEEF,
stage-3 room 82: a Sentry embedded at (208, 200)).

Design call (grokbot): validate the site against the room as it stands, and
when it is blocked move the body to the nearest open cell. Never drop it.

In the 248x248 boot room this paints column x = 26 the way law state 1 does
(y = 24-26 and 29 crystal, 27-28 open), puts site 1 first in the wave order
(run_state.room_counter % 9 == 1), and arms a Hold encounter, whose first
beat calls spawn_wave(1, 0). Then:

  * exactly one body spawns (the spawn is not dropped);
  * no crystal lies under its hitbox;
  * it stands within 3 tiles of site 1 (moved to the nearest open cell).

Control: with the column left open the body keeps site 1 exactly, (208, 200).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_performance import EC, EN, PL, addr, boot_room  # noqa: E402

RS = addr("_run_state")
RS_ROOM_COUNTER = 1
BOTTOM = addr("_room_world_bottom")
KIND = addr("_room_encounter_kind")
TIMER = addr("_room_encounter_timer")
PHASE = addr("_room_encounter_phase")
ROOM_H, WIDE_W = 17, 31
ENCOUNTER_HOLD = 4
BGT_CRYSTAL = 22
ENT_ENEMY = 2
SITE = (26, 25)
LAW_STATE_1 = (24, 25, 26, 29)     # column 26 reads 22 22 22 19 19 22
FAR_HERO = (72, 60)

failures = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        failures.append(msg)


def tile_addr(tx, ty):
    assert ty >= ROOM_H, "the law column sits in the wide room's bottom strip"
    return BOTTOM + (ty - ROOM_H) * WIDE_W + tx


def enemies(pb):
    out = []
    for slot in range(32):
        ep = EN + slot * 28
        if pb.memory[ep] == ENT_ENEMY and pb.memory[ep + 1] & 0x01:
            x = pb.memory[ep + 3] | (pb.memory[ep + 4] << 8)
            y = pb.memory[ep + 7] | (pb.memory[ep + 8] << 8)
            out.append((slot, x, y, pb.memory[ep + 14], pb.memory[ep + 17]))
    return out


GROUND_WALKERS = {0, 2, 3, 13, 32}   # and every id from Facet Ram (33) on


def body_samples(x, y, hitbox, kind):
    """The pixels procgen_spawn.c enemy_spawn_position_clear tests."""
    if kind in GROUND_WALKERS or kind >= 33:   # room_player_position_clear
        return [(x + dx, y + dy) for dx in (2, 8, 13) for dy in (0, 7, 8, 15)]
    ext_x = 14 if (hitbox >> 4) >= 10 else 6
    ext_y = 14 if (hitbox & 0x0F) >= 10 else 6
    if kind == 12:                             # Flutterbat flies a full 16 px
        ext_x = ext_y = 14
    return [(x + 1, y + 1), (x + ext_x, y + 1), (x + 1, y + ext_y), (x + ext_x, y + ext_y)]


def tile(pb, px, py):
    tx, ty = px >> 3, py >> 3
    if ty >= ROOM_H:
        return pb.memory[tile_addr(tx, ty)] & 0x7F
    return pb.memory[addr("_room_tilemap") + ty * 20 + tx] & 0x7F if tx < 20 else None


def run(paint):
    pb = boot_room()
    for i in range(32 * 28):
        pb.memory[EN + i] = 0
    pb.memory[EC] = 0
    pb.memory[PL + 9], pb.memory[PL + 10] = FAR_HERO[0], 0
    pb.memory[PL + 11], pb.memory[PL + 12] = FAR_HERO[1], 0
    for _ in range(10):
        pb.memory[PL + 15] = 255
        pb.tick()
    before = {ty: pb.memory[tile_addr(SITE[0], ty)] for ty in LAW_STATE_1}
    if paint:
        for ty in LAW_STATE_1:
            pb.memory[tile_addr(SITE[0], ty)] = BGT_CRYSTAL
    rc = pb.memory[RS + RS_ROOM_COUNTER]
    pb.memory[RS + RS_ROOM_COUNTER] = (rc - rc % 9 + 10) & 0xFF   # % 9 == 1
    pb.memory[PHASE] = 0
    pb.memory[TIMER] = 200
    pb.memory[KIND] = ENCOUNTER_HOLD
    found = []
    for _ in range(30):
        pb.memory[PL + 15] = 255
        pb.tick()
        found = enemies(pb)
        if found:
            break
    for _ in range(2):
        pb.tick()
    found = enemies(pb)
    under = [sorted({tile(pb, px, py) for px, py in body_samples(x, y, hb, k)} - {None})
             for _, x, y, hb, k in found]
    pb.stop(save=False)
    return before, found, under


def main():
    before, found, _ = run(paint=False)
    check(all(t != BGT_CRYSTAL for t in before.values()),
          f"control: column 26 is open floor before the law paint ({before})")
    check(len(found) == 1, f"control: the Hold beat spawns one body ({len(found)})")
    if found:
        _, x, y, *_ = found[0]
        check((x, y) == (SITE[0] * 8, SITE[1] * 8),
              f"control: an open site 1 keeps its body at (208, 200), got ({x}, {y})")

    _, found, unders = run(paint=True)
    check(len(found) == 1, f"law state 1: the body is moved, not dropped ({len(found)})")
    if found:
        _, x, y, hb, kind = found[0]
        under = unders[0]
        dist = abs(x - SITE[0] * 8) // 8 + abs(y - SITE[1] * 8) // 8
        print(f"     kind {kind} at ({x}, {y}), hitbox {hb:#04x}, tiles its clearance samples read {under}")
        check(BGT_CRYSTAL not in under, "law state 1: no clearance sample of the body is on the crystal")
        check(0 < dist <= 3, f"law state 1: the body stands near site 1 ({dist} tiles)")
    if failures:
        print(f"[wave-site-law] FAIL {len(failures)}")
        return 1
    print("[wave-site-law] PASS a law wall never holds a Director wave body")
    return 0



if __name__ == "__main__":
    sys.exit(main())
