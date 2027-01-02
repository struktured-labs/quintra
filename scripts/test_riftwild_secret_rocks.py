#!/usr/bin/env python3
"""Secret field rocks and their mini dungeons (#1278).

Two ordinary fields per Riftwild region each hold a short row of four field
stones (x 13..16, row 14 or 15) in a cleared patch; one stone of each row is
secret. Rock A's dungeon (world_screen 54..56: entry, a cave fight, a reward
room with an Iron Heart, coins and a full heal) and rock B's (57..59: entry,
a plate puzzle, coins, a heal and a Wild Chart or tool, no heart) are
separate from the fairy ring's (51..53, #1274). One of the two secret rocks
wears a one-pixel hairline crack (a Riftwild art stamp over the stone).

Checks, from one boot into the Riftwild (test_riftwild_secrets.enter):
  * for several seeds, both rock fields are ordinary (no fixture, den, cave
    or ring field), distinct, hold their row, the secret is reachable on
    foot, the row clears the field secret's footprint, and exactly one of
    the two secret stones carries the crack stamp;
  * the Echo Chime makes the secret glint;
  * a primary attack, the Boomerang, the Hookshot, the Titan Glove and
    walking into it leave it a rock; Fuse Bombs, a Rift Bomb and a
    Morningstar swing each break it into a stair, and the row's other
    stones (and a natural field stone elsewhere) never break;
  * each dungeon is walked: rock A's fight holds its gate until the room is
    clear, rock B's plates refuse a wrong order and open on the right one;
    rock A gives an Iron Heart, rock B none; the three dungeons' screens,
    layouts and bits are separate;
  * a cold boot in a reward room, leaving and re-entering, and a dungeon
    trip keep the stair and never refill a claim; a new region clears it.

    uv run --with "pyboy==2.7.0" python scripts/test_riftwild_secret_rocks.py
"""
from __future__ import annotations

import os
from pathlib import Path

from pyboy import PyBoy

import test_riftwild_dens as D
import test_riftwild_fairy_ring as R
import test_riftwild_secrets as S
from quintra_sfx_hooks import listen, sfx_id
from test_riftwild_dens import (
    DOOR, ECHO_CHIME_ID, EN, ENT_ENEMY, GLOVE, PILLAR, PL, PL_WAYGEAR, PORTAL,
    RIFT_BOMB_ID, ROM, RS, RS_WRET, addr, at, calm, entities, feet_on, hold,
    room_tile, teleport_field, tick, wide_tile, ws,
)

STONE, SWITCH, SWITCH_PRESSED = 98, 33, 122
RS_SHRINES = 69   # run_state.powerup_shrines (after rift_caves, +65 u32)
ROCK_A_OPEN, ROCK_A_CLAIM, ROCK_A_GIVEN = 0x20, 0x40, 0x80   # perks hi 13..15
ROCK_B_OPEN, ROCK_B_CLAIM = 0x10, 0x20                       # powerup_shrines
BASE_A, BASE_B = 54, 57
ROW_X, ROW_LEN = 13, 4
RWA_ROCK_CRACK = 99
PL_WILL, PL_WILL_LEVEL = 42, 48   # player.will_charge, player.will_level
STAMP_N = addr("_rw_stamp_n")
STAMP_X, STAMP_Y, STAMP_W, STAMP_ART = (addr("_rw_stamp_x"), addr("_rw_stamp_y"),
                                        addr("_rw_stamp_w"), addr("_rw_stamp_art"))
SHOTS = os.environ.get("QUINTRA_ROCK_SHOTS")
PLATES = [(5, 6), (10, 12), (15, 6)]


def tp(pb, field):
    """teleport_field with the hero calmed and healed first: field foes wear
    the hero down over many teleports, and a fallen hero leaves the play
    screen, where the planted portal never rebuilds the field."""
    calm(pb)
    R.heal(pb)
    teleport_field(pb, field)
    calm(pb)
    R.heal(pb)
    assert pb.memory[D.SCREEN] == 5, f"left the play screen near field {field}"


def shot(pb, name):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        pb.screen.image.save(Path(SHOTS) / f"{name}.png")


def shrines(pb):
    return pb.memory[RS + RS_SHRINES]


def seed_hash(pb):
    s = [pb.memory[RS + 2 + i] for i in range(4)]
    h = s[0] ^ (s[1] * 3 & 255) ^ (s[2] * 5 & 255) ^ (s[3] * 7 & 255)
    return h ^ (pb.memory[RS + R.RS_REGION] * 0x71 & 255)


def ordinary_fields(pb):
    dens = S.DENS[pb.memory[RS + R.RS_REGION] % 3]
    caves = set(pb.memory[R.CAVE_FIELDS:R.CAVE_FIELDS + 3])
    return [f for f in range(36)
            if f not in R.FIXTURE and f not in dens and f not in caves]


def scan(pb, h, skip):
    ok = ordinary_fields(pb)
    f = h % 36
    for _ in range(36):
        if f in ok and f not in skip:
            return f
        f = (f + 1) % 36
    raise AssertionError("no ordinary field")


def rock_field(pb, k):
    """riftwild_rock_field(k), in Python."""
    ring = R.ring_field(pb)
    a = scan(pb, (seed_hash(pb) + 0x3D) & 255, {ring})
    return scan(pb, (seed_hash(pb) + 0xD3) & 255, {ring, a}) if k else a


def rock_pos(pb, k, field):
    """(x, y, cracked) of rock k's secret stone (riftwild_rock_here)."""
    h = seed_hash(pb) ^ (0x5A if k else 0xC3) ^ (field * 7 & 255)
    return ROW_X + (h & 3), 14 + (h >> 2 & 1), (seed_hash(pb) >> 7 & 1) == k


def go_rock(pb, k, rebuild=False):
    """Teleport to rock k's field; rebuild=True regenerates it even when the
    hero already stands there (a seed poke does not rebuild the field)."""
    if rebuild and ws(pb) == rock_field(pb, k):
        tp(pb, next(f for f in ordinary_fields(pb) if f != ws(pb)))
    for _ in range(3):
        field = rock_field(pb, k)
        if ws(pb) != field:
            tp(pb, field)
        if rock_field(pb, k) == field:
            break
    calm(pb)
    x, y, cracked = rock_pos(pb, k, field)
    return field, (x, y), cracked


def opened(pb, k):
    return bool(R.perks_hi(pb) & ROCK_A_OPEN) if k == 0 \
        else bool(shrines(pb) & ROCK_B_OPEN)


def claimed(pb, k):
    return bool(R.perks_hi(pb) & ROCK_A_CLAIM) if k == 0 \
        else bool(shrines(pb) & ROCK_B_CLAIM)


def crack_stamps(pb):
    return [(pb.memory[STAMP_X + i], pb.memory[STAMP_Y + i])
            for i in range(pb.memory[STAMP_N])
            if pb.memory[STAMP_ART + i] == RWA_ROCK_CRACK
            and pb.memory[STAMP_W + i]]


def check_layout(pb, k, seed):
    field, (x, y), cracked = go_rock(pb, k, rebuild=True)
    where = f"seed {seed} rock {'AB'[k]} field {field}"
    assert field in ordinary_fields(pb) and field != R.ring_field(pb), \
        f"{where}: not an ordinary field"
    for i in range(ROW_LEN):
        assert wide_tile(pb, ROW_X + i, y) == STONE, (
            f"{where}: row stone {i} missing (ws {ws(pb)}); patch "
            + str([[wide_tile(pb, xx, yy) for xx in range(12, 18)]
                   for yy in range(12, 18)]))
    # The row never walls a route: two open tiles (a 12 px body needs more
    # than one) past each end, and two rows above and below it.
    for ex in (ROW_X - 2, ROW_X - 1, ROW_X + ROW_LEN, ROW_X + ROW_LEN + 1):
        assert wide_tile(pb, ex, y) in D.WALKABLE, \
            f"{where}: ({ex},{y}) beside the row is not open ground"
    for i in range(ROW_LEN):
        for ey in (y - 2, y - 1, y + 1, y + 2):
            assert wide_tile(pb, ROW_X + i, ey) in D.WALKABLE, \
                f"{where}: ({ROW_X + i},{ey}) next to the row is not open ground"
    seen = S.bfs(pb)
    assert any(n in seen for n in ((x, y + 1), (x, y - 1))), \
        f"{where}: secret ({x},{y}) cannot be reached on foot"
    # The row's patch keeps clear of the field secret's 7x7 footprint.
    fa = pb.memory[S.FA]
    if fa != 0xFF and fa >> 2 == field:
        ax, ay = S.ANCHORS[fa & 3]
        assert not (ax - 1 <= 17 and 12 <= ax + 7 and ay - 1 <= 17 and 12 <= ay + 7), \
            f"{where}: the rock patch overlaps the field secret at {(ax, ay)}"
    stamps = crack_stamps(pb)
    assert stamps == ([(x, y)] if cracked else []), \
        (f"{where}: crack stamps {stamps}, expected "
         f"{[(x, y)] if cracked else 'none'} (seed hash {seed_hash(pb):#x}, "
         f"rock fields {rock_field(pb, 0)}, {rock_field(pb, 1)}, ring {R.ring_field(pb)}, "
         f"caves {list(pb.memory[R.CAVE_FIELDS:R.CAVE_FIELDS + 3])}, "
         f"region {pb.memory[RS + R.RS_REGION]})")
    assert wide_tile(pb, x, y) == STONE and not opened(pb, k)
    return field, (x, y), cracked


def rocks_whole(pb, y, broken=None, why=""):
    for i in range(ROW_LEN):
        if (ROW_X + i, y) != broken:
            assert wide_tile(pb, ROW_X + i, y) == STONE, \
                f"a plain row stone ({ROW_X + i},{y}) broke to {why}"


def sealed(pb, k, rock, why):
    tick(pb, 20)
    assert wide_tile(pb, *rock) == STONE and not opened(pb, k), \
        f"secret rock {'AB'[k]} broke to {why}"
    rocks_whole(pb, rock[1], why=why)
    R.heal(pb)
    calm(pb)


def broke(pb, k, rock, why):
    tick(pb, 30)
    assert opened(pb, k), f"{why} did not break secret rock {'AB'[k]}"
    assert wide_tile(pb, *rock) == PORTAL, f"{why}: no stair where the rock stood"
    assert not crack_stamps(pb), f"{why}: the crack art still covers the stair"
    rocks_whole(pb, rock[1], rock, why)
    R.heal(pb)
    calm(pb)


def reseal(pb, k, field):
    """Clear rock k's bits and rebuild its field, to try the next tool."""
    if k == 0:
        pb.memory[RS + R.RS_PERKS_HI] &= ~(ROCK_A_OPEN | ROCK_A_CLAIM | ROCK_A_GIVEN) & 255
    else:
        pb.memory[RS + RS_SHRINES] &= ~(ROCK_B_OPEN | ROCK_B_CLAIM) & 255
    other = next(f for f in ordinary_fields(pb) if f != field)
    tp(pb, other)
    tp(pb, field)
    calm(pb)


def below(rock):
    return rock[0], rock[1] + 1


def morningstar_break(pb, k, rock):
    """The Morningstar's head orbits 24..39 px out (secondary_heavy.c
    mstar_reach), so a swing from beside the rock passes over it: swing from
    a walkable spot three to five tiles off until the head connects, and
    report which spot did."""
    x, y = rock
    for dx, dy in ((0, 3), (0, 4), (0, 5), (3, 0), (-3, 0), (0, -3), (0, -4),
                   (2, 2), (-2, 2), (2, 3), (-2, 3)):
        spot = (x + dx, y + dy)
        if wide_tile(pb, *spot) not in D.WALKABLE \
                or wide_tile(pb, spot[0], spot[1] + 1) not in D.WALKABLE:
            continue
        R.b_tool(pb, R.MORNINGSTAR, spot, 90)
        if opened(pb, k):
            return spot
    raise AssertionError(f"no Morningstar swing broke secret rock {'AB'[k]}")


def chime_glints(pb, rock):
    calm(pb)
    feet_on(pb, *below(rock))
    tick(pb, 10)
    R.pack_tool(pb, ECHO_CHIME_ID)
    hx, hy = rock[0] * 8, rock[1] * 8
    for _ in range(60):
        pb.tick()
        for i in range(32):
            e = EN + i * D.ENTITY_SIZE
            if pb.memory[e + 1] & 1 and pb.memory[e] not in (0, ENT_ENEMY, D.ENT_PICKUP) \
                    and pb.memory[e + 3] | pb.memory[e + 4] << 8 == hx \
                    and pb.memory[e + 7] | pb.memory[e + 8] << 8 == hy:
                return
    raise AssertionError("the Echo Chime did not make the secret rock glint")


def negatives(pb, k, rock):
    calm(pb)
    feet_on(pb, *below(rock))
    tick(pb, 4)
    R.press(pb, "a")
    sealed(pb, k, rock, "a primary attack")
    R.b_tool(pb, R.BOOMERANG, below(rock))
    sealed(pb, k, rock, "the Boomerang")
    R.b_tool(pb, R.HOOKSHOT, below(rock))
    sealed(pb, k, rock, "the Hookshot")
    feet_on(pb, *below(rock))
    hold(pb, "up", 60)
    sealed(pb, k, rock, "walking into it")
    pb.memory[PL + PL_WAYGEAR] |= GLOVE
    feet_on(pb, *below(rock))
    hold(pb, "up", 60)
    sealed(pb, k, rock, "the Titan Glove")


def natural_stone_holds(pb, skip):
    """A Fuse Bomb against a natural field stone (not a rock row, field
    secret or den) breaks nothing and reveals no stair."""
    for field in ordinary_fields(pb):
        if field in skip:
            continue
        tp(pb, field)
        seen = S.bfs(pb)
        for y in range(1, D.WIDE - 1):
            for x in range(1, D.WIDE - 1):
                if wide_tile(pb, x, y) == STONE and (x, y + 1) in seen \
                        and wide_tile(pb, x, y + 2) in D.WALKABLE:
                    before = (R.perks_hi(pb), shrines(pb))
                    R.b_tool(pb, R.BOMBS, (x, y + 1), 120)
                    tick(pb, 20)
                    assert wide_tile(pb, x, y) == STONE, \
                        f"field {field}: a natural stone ({x},{y}) broke to a bomb"
                    assert (R.perks_hi(pb), shrines(pb)) == before
                    assert not any(wide_tile(pb, xx, yy) == PORTAL
                                   for yy in range(y - 3, y + 4)
                                   for xx in range(x - 3, x + 4)
                                   if 0 <= xx < D.WIDE and 0 <= yy < D.WIDE), \
                        f"field {field}: a bomb on a natural stone revealed a stair"
                    R.heal(pb)
                    return field
    raise AssertionError("no reachable natural field stone to bomb")


def room(pb, base, n):
    assert ws(pb) == base + n, f"expected hidden room {base + n}, got {ws(pb)}"
    assert pb.memory[D.WORLD_W] == 160 and pb.memory[D.LARGE] == 0
    D.assert_music(pb, D.MUSIC_RIFTWILD_DEN, f"hidden room {base + n}")
    if n:
        assert room_tile(pb, 0, 8) == DOOR and room_tile(pb, 0, 9) == DOOR, \
            f"room {base + n} lost its way back"


def layout(pb):
    return tuple(room_tile(pb, x, y) for y in range(17) for x in range(20))


def solve_plates(pb):
    heard = listen(pb, addr)
    refuse, clear = sfx_id("SFX_REFUSE"), sfx_id("SFX_CLEAR")
    counts = [sum(room_tile(pb, px - 1 + i, py - 2) == STONE for i in range(3))
              for px, py in PLATES]
    assert sorted(counts) == [1, 2, 3], f"plate crystal counts {counts}"
    order = sorted(range(3), key=lambda i: counts[i])
    # #2092: a wrong first plate refuses, once, however long the hero stands
    # on it (it used to be silent).
    feet_on(pb, 10, 9); tick(pb, 4)
    done = len(heard)
    feet_on(pb, *PLATES[order[2]]); tick(pb, 40)
    assert heard[done:].count(("sfx", refuse)) == 1, \
        f"a wrong first plate did not refuse exactly once: {heard[done:]}"
    assert all(room_tile(pb, *p) == SWITCH for p in PLATES), "a wrong first plate sank"
    # The first plate plays the pads' first step: C5 with the sparkle.
    done = len(heard)
    feet_on(pb, *PLATES[order[0]]); tick(pb, 10)
    assert room_tile(pb, *PLATES[order[0]]) == SWITCH_PRESSED, "the first plate did not sink"
    assert ("step", None) in heard[done:] and ("rune", 0) in heard[done:], \
        f"the first plate did not play the first step: {heard[done:]}"
    # The wrong plate second lifts the first, with the refusal.
    done = len(heard)
    feet_on(pb, *PLATES[order[2]]); tick(pb, 10)
    assert all(room_tile(pb, *p) == SWITCH for p in PLATES), "a wrong plate did not lift the rest"
    assert ("sfx", refuse) in heard[done:], f"a wrong plate did not refuse: {heard[done:]}"
    assert room_tile(pb, 19, 8) == PILLAR, "a wrong order opened the gate"
    done = len(heard)
    for i in order:
        feet_on(pb, 10, 9); tick(pb, 4)
        feet_on(pb, *PLATES[i]); tick(pb, 10)
    shot(pb, "rock_b_plates")
    assert room_tile(pb, 19, 8) == DOOR, "the right plate order did not open the gate"
    # Rising steps C5, E5, then the gate's sting (the clear, from G5).
    notes = [d for t, d in heard[done:] if t == "rune"]
    assert notes == [0, 2] and ("sfx", clear) in heard[done:], \
        f"the right order did not rise C5, E5, then the sting: {heard[done:]}"


def walk_in(pb, k, field, rock, first):
    """Field -> entry -> trial -> reward; returns the trial room's layout."""
    base = BASE_B if k else BASE_A
    calm(pb)
    feet_on(pb, *rock)
    tick(pb, 150)
    room(pb, base, 0)
    assert pb.memory[RS + RS_WRET] & 0x3F == field, "parent field not kept"
    assert room_tile(pb, 3, 3) == PORTAL, "entry stair back up missing"
    R.east(pb)
    room(pb, base, 1)
    trial = layout(pb)
    if first:
        assert room_tile(pb, 19, 8) == PILLAR, "the trial door opened early"
        if k == 0:
            assert entities(pb, ENT_ENEMY), "rock A's cave holds no fight"
            shot(pb, "rock_a_fight")
            calm(pb)
            for _ in range(60):
                pb.tick()
                if room_tile(pb, 19, 8) == DOOR:
                    break
            assert room_tile(pb, 19, 8) == DOOR, "clearing the cave did not open it"
        else:
            assert not entities(pb, ENT_ENEMY), "rock B's puzzle room holds a fight"
            solve_plates(pb)
        pb.memory[PL + 2] = 1   # the reward room's heal must restore it
    else:
        assert room_tile(pb, 19, 8) == DOOR and not entities(pb, ENT_ENEMY), \
            "a claimed trial came back"
        R.heal(pb)
    R.east(pb)
    room(pb, base, 2)
    assert room_tile(pb, 16, 13) == PORTAL, "reward room stair missing"
    return trial


def leave(pb, field, rock):
    feet_on(pb, 16, 13)
    tick(pb, 150)
    assert ws(pb) == field and pb.memory[D.WORLD_W] == 248, \
        f"the stair did not climb back to field {field} (ws={ws(pb)})"
    assert wide_tile(pb, *rock) == PORTAL, "the broken rock's stair closed"


def dungeon_a(pb, field, rock):
    trial = walk_in(pb, 0, field, rock, first=True)
    assert pb.memory[PL + 2] == pb.memory[PL + 1], "rock A's reward did not heal"
    assert R.hearts_waiting(pb), "no Iron Heart in rock A's reward room"
    assert len(R.coins(pb)) >= 2, "no coins in rock A's reward room"
    assert R.perks_hi(pb) & ROCK_A_GIVEN and not claimed(pb, 0)
    shot(pb, "rock_a_reward")
    pb = R.power_cycle(pb)
    room(pb, BASE_A, 2)
    assert R.hearts_waiting(pb) and not R.coins(pb), "resume refilled or lost rock A's reward"
    hp_max = pb.memory[PL + 1]
    e = R.hearts_waiting(pb)[0]
    at(pb, pb.memory[e + 3] | pb.memory[e + 4] << 8,
       (pb.memory[e + 7] | pb.memory[e + 8] << 8) - 8)
    tick(pb, 30)
    assert pb.memory[PL + 1] == hp_max + 2, "rock A's Iron Heart did not give +2 max HP"
    assert claimed(pb, 0), "taking the Iron Heart did not claim rock A"
    leave(pb, field, rock)
    walk_in(pb, 0, field, rock, first=False)
    assert not R.hearts_waiting(pb) and not R.coins(pb), "rock A's reward refilled"
    leave(pb, field, rock)
    return pb, trial


def dungeon_b(pb, field, rock):
    hp_max = pb.memory[PL + 1]
    trial = walk_in(pb, 1, field, rock, first=True)
    assert pb.memory[PL + 2] == pb.memory[PL + 1], "rock B's reward did not heal"
    assert not R.hearts_waiting(pb) and pb.memory[PL + 1] == hp_max, \
        "rock B's dungeon gave a heart container"
    assert len(R.coins(pb)) >= 3, "no coins in rock B's reward room"
    assert claimed(pb, 1), "rock B's reward did not claim as it appeared"
    shot(pb, "rock_b_reward")
    pb = R.power_cycle(pb)
    room(pb, BASE_B, 2)
    assert not R.coins(pb), "resume refilled rock B's reward"
    leave(pb, field, rock)
    walk_in(pb, 1, field, rock, first=False)
    assert not R.coins(pb), "rock B's reward refilled"
    leave(pb, field, rock)
    return pb, trial


def ring_trial_layout(pb):
    """The fairy ring's trial room, for the distinctness check."""
    ws_was = ws(pb)
    pb.memory[RS + R.RS_PERKS_HI] |= R.OPEN
    field, heart = R.go_ring(pb)
    feet_on(pb, *heart); tick(pb, 150)
    R.east(pb)
    assert ws(pb) == R.BASE + 1
    trial = layout(pb)
    R.heal(pb)
    calm(pb)
    return trial, field, heart, ws_was


def main():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    S.enter(pb)
    seen_fields, cracks = set(), set()
    for seed in R.SEEDS:
        if seed is not None:
            for i in range(4):
                pb.memory[RS + 2 + i] = seed >> (8 * i) & 255
            # One build under the new seed first: it refreshes the secret
            # cave fields that the rock (and ring) field choice skips.
            tp(pb, 2 if ws(pb) != 2 else 4)
        fa, _, ca = check_layout(pb, 0, seed)
        fb, _, cb = check_layout(pb, 1, seed)
        assert fa != fb, f"seed {seed}: both rocks in field {fa}"
        assert ca != cb, f"seed {seed}: the crack must mark exactly one rock"
        seen_fields |= {fa, fb}
        cracks.add(ca)
    assert len(seen_fields) > 2, f"every seed picked the same rock fields {seen_fields}"
    assert cracks == {True, False}, "the seed never moved the crack between rocks"

    # Rock A (last seed): hint, wrong verbs, then each breaking tool.
    field_a, rock_a, cracked_a = go_rock(pb, 0)
    feet_on(pb, rock_a[0], rock_a[1] + 3); tick(pb, 60)
    shot(pb, "rock_a_row" + ("_cracked" if cracked_a else ""))
    chime_glints(pb, rock_a)
    sealed(pb, 0, rock_a, "the Echo Chime")
    # The Rift Bomb first, while the Pack holds no key items (they add cells
    # before the tools; test_riftwild_fairy_ring.negatives).
    calm(pb)
    feet_on(pb, *below(rock_a)); tick(pb, 4)
    R.pack_tool(pb, RIFT_BOMB_ID)
    broke(pb, 0, rock_a, "a Rift Bomb")
    reseal(pb, 0, field_a)
    assert wide_tile(pb, *rock_a) == STONE, "reseal left the stair"
    negatives(pb, 0, rock_a)
    # A tier-0 Fuse Bomb (radius 1) under the plain stone exactly two columns
    # from the secret (there is always one in a row of four) hits the stone
    # beside the secret but not the secret: only its own tile counts.
    far = next(x for x in (rock_a[0] - 2, rock_a[0] + 2)
               if ROW_X <= x < ROW_X + ROW_LEN)
    # Will raises the bomb's tile radius (will_b_tier); hold it at tier 0.
    pb.memory[PL + PL_WILL] = pb.memory[PL + PL_WILL_LEVEL] = 0
    R.b_tool(pb, R.BOMBS, (far, rock_a[1] + 1), 120)
    sealed(pb, 0, rock_a, "a Fuse Bomb on a plain stone beside it")
    R.b_tool(pb, R.BOMBS, below(rock_a), 120)
    broke(pb, 0, rock_a, "Fuse Bombs")
    reseal(pb, 0, field_a)
    # A swing from beside it passes over it (the head orbits wide).
    R.b_tool(pb, R.MORNINGSTAR, below(rock_a), 90)
    sealed(pb, 0, rock_a, "a Morningstar swing whose head never touched it")
    morningstar_break(pb, 0, rock_a)
    broke(pb, 0, rock_a, "a Morningstar swing")
    assert not opened(pb, 1) and not R.perks_hi(pb) & R.OPEN, \
        "breaking rock A opened another hidden dungeon"
    shot(pb, "rock_a_stair")

    # Rock B: the Morningstar (Fuse and Rift Bombs share the path; rock A).
    field_b, rock_b, _ = go_rock(pb, 1)
    shot(pb, "rock_b_row")
    morningstar_break(pb, 1, rock_b)
    broke(pb, 1, rock_b, "a Morningstar swing")
    assert not claimed(pb, 0) and not claimed(pb, 1)

    natural_stone_holds(pb, {field_a, field_b})

    # The dungeons.
    go_rock(pb, 0)
    pb, trial_a = dungeon_a(pb, field_a, rock_a)
    go_rock(pb, 1)
    pb, trial_b = dungeon_b(pb, field_b, rock_b)
    assert not R.perks_hi(pb) & (R.OPEN | R.CLAIM | R.GIVEN), \
        "the rock dungeons touched the fairy ring's bits"
    trial_r, *_ = ring_trial_layout(pb)
    assert len({trial_a, trial_b, trial_r}) == 3, "two hidden dungeons share a layout"

    # Persistence across a field change and a same-region dungeon trip.
    for k, field, rock in ((0, field_a, rock_a), (1, field_b, rock_b)):
        assert go_rock(pb, k)[:2] == (field, rock), "a rock moved"
        assert wide_tile(pb, *rock) == PORTAL, "a broken rock healed over"
    R.dungeon_trip(pb, 1)
    assert opened(pb, 0) and claimed(pb, 0) and opened(pb, 1) and claimed(pb, 1), \
        "a dungeon trip lost the rocks"
    assert go_rock(pb, 0)[:2] == (field_a, rock_a) and wide_tile(pb, *rock_a) == PORTAL
    # A new region clears every rock bit and picks new rocks.
    R.dungeon_trip(pb, 3)
    assert pb.memory[RS + R.RS_REGION] == 1
    assert not R.perks_hi(pb) & (ROCK_A_OPEN | ROCK_A_CLAIM | ROCK_A_GIVEN) \
        and not shrines(pb) & (ROCK_B_OPEN | ROCK_B_CLAIM), "a new region kept the rock bits"
    for k in (0, 1):
        _, rock, _ = check_layout(pb, k, "region 1")
        assert wide_tile(pb, *rock) == STONE
    print(f"[riftwild-secret-rocks] PASS rock fields {sorted(seen_fields)}; bombs, "
          "Rift Bombs and the Morningstar break only the secret; A's cave fight "
          "and Iron Heart, B's plates and no heart; distinct, persistent, regional")
    pb.stop(save=False)


if __name__ == "__main__":
    main()
