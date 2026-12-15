#!/usr/bin/env python3
"""The fairy-ring Morningstar secret and its mini dungeon (#1274).

One ordinary field per Riftwild region always holds the fairy-ring set piece
(piece 9); nothing marks it. A Morningstar swing started by a hero standing
inside the ring opens a stair in its heart, to three compact rooms on
world_screen 51..53: an entry, a trial fight whose east door opens when the
room is clear, and a reward room (Iron Heart, coins, full heal).

Checks, from one boot into the Riftwild (test_riftwild_secrets.enter):
  * for several run seeds, the computed ring field holds the ring, its stumps
    are whole, and its heart is reachable on foot from the trail;
  * the Echo Chime makes the heart glint (and opens nothing);
  * a primary attack, the Boomerang, the Hookshot, Fuse Bombs, a Rift Bomb
    and the Titan Glove inside or against the ring, and a Morningstar swing
    from outside it, do not open it;
  * a Morningstar swing inside it does; the stair leads to room 51, the
    trial room holds its east door until the room is clear, the reward room
    lays out the Iron Heart and coins and heals fully;
  * leaving the reward uncollected keeps it (it is laid out again); taking
    the Iron Heart gives +2 max HP and sets the claim, after which neither
    the fight nor the reward comes back;
  * every room keeps a way home, and the stair stays open on re-entry;
  * a new region clears the ring's bits and picks its own ring field.

    uv run --with "pyboy==2.7.0" python scripts/test_riftwild_fairy_ring.py
"""
from __future__ import annotations

import io
import os
from pathlib import Path

from pyboy import PyBoy

import test_riftwild_dens as D
import test_riftwild_secrets as S
from quintra_topology import STAGE_BOSS_ROOM
from test_riftwild_dens import (
    DOOR, ECHO_CHIME_ID, EN, ENT_ENEMY, ENT_PICKUP, GLOVE, PICKUP_ITEM, PILLAR,
    PL, PL_INV, PL_WAYGEAR, PORTAL, RIFT_BOMB_ID, ROM, RS, RS_WMODE, RS_WRET,
    SCREEN, WIDE, addr, at, calm, entities, feet_on, hold, press_until,
    room_tile, teleport_field, tick, wide_tile, ws,
)

RS_SEED, RS_REGION, RS_PERKS_HI = 2, 46, 96   # run_state.stage_perks >> 8
OPEN, CLAIM, GIVEN, HIDDEN_MASK = 0x04, 0x08, 0x10, 0xFC   # bits 10..12; 10..15
HP_CAP = 16
BASE = 51
RING_PIECE, STUMP, FLOWER = 9, 99, 96
SETPIECE_ID, SETPIECE_X, SETPIECE_Y = (
    addr("_riftwild_setpiece_id"), addr("_riftwild_setpiece_x"),
    addr("_riftwild_setpiece_y"))
CAVE_FIELDS = addr("_secret_cave_fields")
FIXTURE = {1, 3, 5, 8, 16, 17, 21, 23, 27, 29, 30, 32, 34}
RING = ["..kkk..", ".k...k.", "k.fff.k", "..f$f..", "..fff..", ".k...k.",
        "..kkk.."]
IRON_HEART_INDEX = 10
HOOKSHOT, MORNINGSTAR, BOMBS, BOOMERANG = 46, 47, 48, 45
SELECTED_TOOL = addr("_selected_tool")
TOOL_ROW = {RIFT_BOMB_ID: 0, ECHO_CHIME_ID: 1}   # dungeon_tools.c tool_ids
SEEDS = (None, 0x1234ABCD, 0x00C0FFEE, 0x7E57BEEF)
SHOTS = os.environ.get("QUINTRA_RING_SHOTS")


def shot(pb, name):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        pb.screen.image.save(Path(SHOTS) / f"{name}.png")


def perks_hi(pb):
    return pb.memory[RS + RS_PERKS_HI]


def ring_field(pb):
    """riftwild_ring_field(), in Python: a seeded start, then the first
    ordinary field (not a fixture, den or secret-cave field)."""
    s = [pb.memory[RS + RS_SEED + i] for i in range(4)]
    region = pb.memory[RS + RS_REGION]
    h = s[0] ^ (s[1] * 3 & 255) ^ (s[2] * 5 & 255) ^ (s[3] * 7 & 255)
    h ^= region * 0x71 & 255
    h = (h + 0xA7) & 255
    dens = S.DENS[region % 3]
    caves = set(pb.memory[CAVE_FIELDS:CAVE_FIELDS + 3])
    f = h % 36
    for _ in range(36):
        if f not in FIXTURE and f not in dens and f not in caves:
            return f
        f = (f + 1) % 36
    raise AssertionError("no ordinary field")


def go_ring(pb):
    """Teleport to the ring field (recomputed after the build, in case the
    seed moved the secret caves) and return (field, heart)."""
    for _ in range(3):
        field = ring_field(pb)
        if ws(pb) != field:
            teleport_field(pb, field)
        if ring_field(pb) == field:
            break
    calm(pb)
    assert pb.memory[SETPIECE_ID] == RING_PIECE, (
        f"field {field}: set piece {pb.memory[SETPIECE_ID]}, not the fairy ring")
    x0, y0 = pb.memory[SETPIECE_X], pb.memory[SETPIECE_Y]
    for dy, row in enumerate(RING):
        for dx, c in enumerate(row):
            if c == "k":
                assert wide_tile(pb, x0 + dx, y0 + dy) == STUMP, \
                    f"field {field}: ring stump ({x0 + dx},{y0 + dy}) missing"
    return field, (x0 + 3, y0 + 3)


def heal(pb):
    pb.memory[PL + 2] = pb.memory[PL + 1]


def sealed(pb, heart, why):
    tick(pb, 20)
    assert wide_tile(pb, *heart) != PORTAL and not perks_hi(pb) & OPEN, \
        f"the ring opened to {why}"
    heal(pb)
    calm(pb)


def equip(pb, item):
    pb.memory[PL + PL_WAYGEAR] |= 0x10 << (item - 45)   # key item bit (#302)
    pb.memory[PL + 18] = item
    pb.memory[PL + 19] = 0
    pb.memory[PL + 4] = max(pb.memory[PL + 4], 9)


def press(pb, button, frames=60):
    pb.button_press(button)
    tick(pb, 3)
    pb.button_release(button)
    tick(pb, frames)


def b_tool(pb, item, tile, frames=80):
    calm(pb)
    equip(pb, item)
    feet_on(pb, *tile)
    tick(pb, 2)
    press(pb, "b", frames)


def pack_tool(pb, item_id):
    """Use a dungeon tool from the Pack, as test_riftwild_dens rings the
    Echo Chime: a tap of A on the selected slot."""
    inv = PL + PL_INV
    for k in range(16):   # the tool alone in the Pack, as in that test
        pb.memory[inv + k] = 0xFF
    pb.memory[inv] = item_id
    press_until(pb, "start", 9)
    tick(pb, 20)
    pb.button("right"); tick(pb, 20)
    # The Pack remembers its focus; point it at the tool's row.
    pb.memory[SELECTED_TOOL] = TOOL_ROW[item_id]
    pb.button_press("a"); tick(pb, 4); pb.button_release("a")
    for _ in range(120):
        pb.tick()
        if pb.memory[SCREEN] == 5:
            break
    assert pb.memory[SCREEN] == 5, f"a tap of A did not use tool {item_id}"


def outside(pb, heart):
    """A walkable tile two columns clear of the ring, on the heart's row
    (or the rows beside it)."""
    hx, hy = heart
    for y in (hy, hy - 1, hy + 1, hy - 2, hy + 2):
        for x in (hx - 5, hx + 5, hx - 6, hx + 6):
            if 0 < x < WIDE - 1 and wide_tile(pb, x, y) in D.WALKABLE \
                    and wide_tile(pb, x, y + 1) in D.WALKABLE:
                return x, y
    raise AssertionError(f"no walkable spot outside the ring at {heart}")


def chime_glints(pb, heart):
    calm(pb)
    feet_on(pb, *heart)
    tick(pb, 10)
    pack_tool(pb, ECHO_CHIME_ID)
    hx, hy = heart[0] * 8, heart[1] * 8
    for _ in range(60):
        pb.tick()
        for i in range(32):
            e = EN + i * D.ENTITY_SIZE
            if pb.memory[e + 1] & 1 and pb.memory[e] not in (0, ENT_ENEMY, ENT_PICKUP) \
                    and pb.memory[e + 3] | pb.memory[e + 4] << 8 == hx \
                    and pb.memory[e + 7] | pb.memory[e + 8] << 8 == hy:
                shot(pb, "chime_glint")
                return
    raise AssertionError("the Echo Chime did not make the ring's heart glint")


def negatives(pb, heart):
    hx, hy = heart
    inside = (hx, hy + 1)   # a meadow flower inside the ring
    # First, while the Pack holds no key items (they add cells before the
    # tools).
    calm(pb)
    feet_on(pb, *inside)
    tick(pb, 4)
    pack_tool(pb, RIFT_BOMB_ID)
    tick(pb, 60)
    sealed(pb, heart, "a Rift Bomb")
    calm(pb)
    feet_on(pb, *inside)
    tick(pb, 4)
    press(pb, "a")
    sealed(pb, heart, "a primary attack")
    b_tool(pb, BOOMERANG, inside)
    sealed(pb, heart, "the Boomerang")
    b_tool(pb, HOOKSHOT, inside)
    sealed(pb, heart, "the Hookshot")
    b_tool(pb, BOMBS, inside, 120)
    sealed(pb, heart, "Fuse Bombs")
    pb.memory[PL + PL_WAYGEAR] |= GLOVE
    feet_on(pb, hx - 2, hy + 1)
    hold(pb, "left", 60)
    feet_on(pb, hx, hy + 2)
    hold(pb, "down", 60)
    sealed(pb, heart, "the Titan Glove")
    b_tool(pb, MORNINGSTAR, outside(pb, heart), 90)
    sealed(pb, heart, "a Morningstar swing from outside")


def room(pb, n, heal_first=True):
    assert ws(pb) == BASE + n, f"expected ring room {BASE + n}, got {ws(pb)}"
    assert pb.memory[D.WORLD_W] == 160 and pb.memory[D.LARGE] == 0, \
        "ring rooms are compact"
    D.assert_music(pb, D.MUSIC_RIFTWILD_DEN, f"ring room {n}")
    if heal_first:
        heal(pb)
    if n:
        assert room_tile(pb, 0, 8) == DOOR and room_tile(pb, 0, 9) == DOOR, \
            f"ring room {n} lost its way back"


def east(pb):
    at(pb, 144, 60)
    tick(pb, 150)


def hearts_waiting(pb):
    return [e for e in entities(pb, ENT_PICKUP)
            if pb.memory[e + 17] == PICKUP_ITEM
            and pb.memory[e + 18] == IRON_HEART_INDEX]


def walk_in(pb, field, heart, cleared, heal_first=True):
    """Field -> entry -> trial -> reward room."""
    calm(pb)
    feet_on(pb, *heart)
    tick(pb, 150)
    room(pb, 0)
    assert pb.memory[RS + RS_WRET] & 0x3F == field, "parent field not kept"
    assert room_tile(pb, 3, 3) == PORTAL, "entry stair back up missing"
    assert room_tile(pb, 19, 8) == DOOR, "entry east door shut"
    east(pb)
    room(pb, 1)
    if cleared:
        assert not entities(pb, ENT_ENEMY), "a claimed ring's trial refilled"
        assert room_tile(pb, 19, 8) == DOOR, "a claimed trial kept its door shut"
    else:
        assert entities(pb, ENT_ENEMY), "the trial room holds no fight"
        assert room_tile(pb, 19, 8) == PILLAR, "the trial door opened early"
        shot(pb, "trial")
        calm(pb)   # the harness skips the fight itself
        for _ in range(60):
            pb.tick()
            if room_tile(pb, 19, 8) == DOOR:
                break
        assert room_tile(pb, 19, 8) == DOOR, "clearing the trial did not open it"
    if not heal_first:
        pb.memory[PL + 2] = 1   # the reward room's heal must restore it
    east(pb)
    room(pb, 2, heal_first)
    assert room_tile(pb, 16, 13) == PORTAL, "reward room stair missing"


def leave(pb, field, heart):
    feet_on(pb, 16, 13)
    tick(pb, 150)
    assert ws(pb) == field and pb.memory[D.WORLD_W] == 248, \
        f"the stair did not climb back to field {field} (ws={ws(pb)})"
    assert wide_tile(pb, *heart) == PORTAL, "the opened stair closed"


def coins(pb):
    return [e for e in entities(pb, ENT_PICKUP) if pb.memory[e + 17] != PICKUP_ITEM]


def dungeon(pb, field, heart):
    walk_in(pb, field, heart, cleared=False, heal_first=False)
    assert pb.memory[PL + 2] == pb.memory[PL + 1], "the reward room did not heal"
    assert hearts_waiting(pb), "no Iron Heart in the reward room"
    assert len(coins(pb)) >= 2, "no coins"
    assert perks_hi(pb) & GIVEN, "the coins and heal were not recorded"
    assert not perks_hi(pb) & CLAIM, "claimed before the Iron Heart was taken"
    shot(pb, "reward")
    # Suspend here and cold boot: the run resumes in room 53 (inside the
    # widened SRAM_MAX_WORLD_SCREEN), the Iron Heart laid out again.
    pb = power_cycle(pb)
    room(pb, 2)
    assert pb.memory[RS + RS_WRET] & 0x3F == field, "parent field lost on resume"
    assert hearts_waiting(pb) and perks_hi(pb) & OPEN, "resume lost the ring state"
    assert not coins(pb), "the coins were laid out again (a farm)"
    # Leave it lying there: it waits for the hero.
    leave(pb, field, heart)
    walk_in(pb, field, heart, cleared=False)
    hearts = hearts_waiting(pb)
    assert hearts, "an uncollected Iron Heart was lost"
    assert not coins(pb), "the coins were laid out again (a farm)"
    hp_max = pb.memory[PL + 1]
    e = hearts[0]
    at(pb, pb.memory[e + 3] | pb.memory[e + 4] << 8,
       (pb.memory[e + 7] | pb.memory[e + 8] << 8) - 8)
    tick(pb, 30)
    assert not hearts_waiting(pb), "the Iron Heart was not picked up"
    assert pb.memory[PL + 1] == hp_max + 2, \
        f"max HP {hp_max} -> {pb.memory[PL + 1]}, expected +2"
    assert perks_hi(pb) & CLAIM, "taking the Iron Heart did not claim the ring"
    leave(pb, field, heart)
    walk_in(pb, field, heart, cleared=True)
    assert not hearts_waiting(pb), "the reward refilled after the claim"
    leave(pb, field, heart)
    return pb


def power_cycle(pb):
    """Suspend and cold boot through battery SRAM (test_riftwild_dens)."""
    ram = io.BytesIO(bytes(0x8000))
    tick(pb, 4)
    pb.stop(save=True, ram_file=ram)
    ram.seek(0)
    second = PyBoy(str(ROM), window="null", cgb=True, ram_file=ram)
    tick(second, 240)
    second.button("a"); tick(second, 90)
    assert second.memory[SCREEN] == 5, "cold boot did not resume the room"
    return second


def dungeon_trip(pb, stage):
    """Leave stage `stage`'s boss room for the Riftwild, as the game does
    after a Colossus (test_riftwild_dens.dungeon_trip)."""
    pb.memory[RS + RS_WMODE] = 0
    pb.memory[RS + D.RS_ROOM] = STAGE_BOSS_ROOM[stage]
    pb.memory[RS + D.RS_BOSSES] = stage + 1
    pb.memory[D.WORLD_W], pb.memory[D.WORLD_H] = 160, 136
    pb.memory[D.CAMERA_X] = pb.memory[D.CAMERA_Y] = 0
    calm(pb)
    pb.memory[D.TM + 16 * 20 + 9] = DOOR
    pb.memory[D.TM + 16 * 20 + 10] = DOOR
    at(pb, 72, 120)
    tick(pb, 180)
    assert pb.memory[RS + RS_WMODE] == 1, "did not return to the Riftwild"


def main():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    S.enter(pb)
    fields = set()
    for seed in SEEDS:
        if seed is not None:
            for i in range(4):
                pb.memory[RS + RS_SEED + i] = seed >> (8 * i) & 255
        field, heart = go_ring(pb)
        fields.add(field)
        assert heart in S.bfs(pb), f"seed {seed}: ring heart {heart} not reachable on foot"
        assert wide_tile(pb, *heart) != PORTAL and not perks_hi(pb) & OPEN
    assert len(fields) > 1, f"every seed picked the same ring field {fields}"
    # The last seed's ring: the whole secret.
    field, heart = go_ring(pb)
    feet_on(pb, heart[0], heart[1] + 5); tick(pb, 120)
    shot(pb, "ring")
    chime_glints(pb, heart)
    sealed(pb, heart, "the Echo Chime")
    negatives(pb, heart)
    calm(pb)
    equip(pb, MORNINGSTAR)
    feet_on(pb, *heart)
    tick(pb, 4)
    press(pb, "b", 30)
    assert perks_hi(pb) & OPEN, "a Morningstar swing inside the ring did not open it"
    assert wide_tile(pb, *heart) == PORTAL, "no stair in the ring's heart"
    assert ws(pb) == field, "the stair opened underfoot swallowed the hero"
    shot(pb, "opened")
    pb = dungeon(pb, field, heart)
    # The stair and the ring survive leaving the field.
    other = next(f for f in sorted(set(range(36)) - S.FIXTURES) if f != field)
    teleport_field(pb, other)
    field2, heart2 = go_ring(pb)
    assert (field2, heart2) == (field, heart), "the ring moved"
    assert wide_tile(pb, *heart) == PORTAL, "the stair closed after leaving"
    # A dungeon trip in the same region keeps the ring opened and claimed.
    dungeon_trip(pb, 1)
    assert perks_hi(pb) & (OPEN | CLAIM) == OPEN | CLAIM, "a dungeon trip lost the ring"
    assert go_ring(pb) == (field, heart) and wide_tile(pb, *heart) == PORTAL
    # The fourth Colossus opens region 1 (regional_riftwild.c
    # current_region): the ring's bits clear and the region picks its own.
    dungeon_trip(pb, 3)
    assert pb.memory[RS + RS_REGION] == 1, "the fourth Colossus kept region 0"
    assert not perks_hi(pb) & HIDDEN_MASK, "a new region kept the old ring's bits"
    field, heart = go_ring(pb)
    assert wide_tile(pb, *heart) != PORTAL, "a new region's ring starts open"
    assert heart in S.bfs(pb), "region 1 ring heart not reachable on foot"
    # A hero at HP_CAP could never take an Iron Heart (the pickup refuses a
    # capped stat): the ring is claimed with the coins alone.
    pb.memory[PL + 1] = HP_CAP
    calm(pb)
    equip(pb, MORNINGSTAR)
    feet_on(pb, heart[0], heart[1] + 1)
    tick(pb, 4)
    press(pb, "b", 30)
    assert perks_hi(pb) & OPEN, "region 1 ring did not open"
    walk_in(pb, field, heart, cleared=False)
    assert not hearts_waiting(pb), "an Iron Heart was laid out for a capped hero"
    assert len(coins(pb)) >= 2 and perks_hi(pb) & CLAIM, \
        "a capped hero's ring was not claimed with its coins"
    leave(pb, field, heart)
    assert pb.memory[RS + RS_WMODE] == 1
    pb.stop(save=False)
    print(f"[riftwild-fairy-ring] PASS ring fields {sorted(fields)}; only a "
          "Morningstar swing inside opens it; 3-room dungeon solved, reward "
          "kept until taken, claimed once, stair persists")


if __name__ == "__main__":
    main()
