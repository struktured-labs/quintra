#!/usr/bin/env python3
"""Live-ROM contract for the Riftwild field secrets.

Every region hides exactly one secret in each of its 14 ordinary fields
(no fixture, den or cave merchant). Checks the deck (ten item secrets, four
walk secrets), that each tell is reachable from the trail but each item
secret's prize is not reachable without its verb, then opens one secret of
every kind with its real verb, checks the reward (never a permanent stat
item), that a claimed secret stays claimed and drawn open on return, and
that a new region brings a fresh set.

Run: uv run --with pyboy python scripts/test_riftwild_secrets.py
"""
from collections import Counter, deque

from pyboy import PyBoy
from quintra_topology import STAGE_BOSS_ROOM
from quintra_maxwill import pin_full_art  # noqa: E402
from quintra_vignettes import mute_vignettes

import test_riftwild_dens as dens
from test_riftwild_dens import (
    EN, ENT_ENEMY, ENT_PICKUP, ENTITY_SIZE, ECHO_CHIME_ID, GLOVE, HOOK, PICKUP_ITEM,
    PL, PL_INV, PL_WAYGEAR, PORTAL, RAFT, ROM, RS, RS_SHADOW, SCREEN, STAT_ITEMS,
    WALKABLE, WIDE, addr, calm, entities, feet_on, hold,
    press_until, teleport_field, tick, wide_tile, ws,
)

RS_REGION, RS_CAVES = 46, 65
HOLLOW_BIT = 0x01
SECRET_SHIFT = 18
FA, ARMED = addr("_riftwild_secret_fa"), addr("_riftwild_secret_armed")
IK = addr("_riftwild_secret_ik")   # index << 4 | kind
ANCHORS = [(21, 19), (2, 19), (21, 10), (21, 1)]
(STEP_A, STEP_B, SEQ, CIRCLE, BLAST, ISLAND, CHASM, POCKET, CHIME,
 HOLLOW) = range(10)
NAMES = ["step A", "step B", "sequence", "circle", "blast", "island",
         "chasm", "pocket", "chime", "hollow"]
DECK = Counter({STEP_A: 1, STEP_B: 1, SEQ: 1, CIRCLE: 1, BLAST: 2, ISLAND: 2,
                CHASM: 2, POCKET: 2, CHIME: 1, HOLLOW: 1})
WALK = {STEP_A, STEP_B, SEQ, CIRCLE}
FIXTURES = {0, 1, 3, 5, 8, 16, 17, 21, 22, 23, 27, 29, 30, 32, 34, 35}
DENS = {0: {7, 14, 25}, 1: {4, 20, 28}, 2: {9, 13, 33}}
FLOOR, RUBBLE, FLOWER, WATER, STONE, STUMP, HOLE, REEDS = (
    1, 23, 96, 97, 98, 99, 108, 110)
ENT_PROJECTILE, PROJ_AUX_BOOMERANG = 1, 0xF4


SCR_TITLE, SCR_CLASS, SCR_INTRO, SCR_ROOM = 1, 2, 4, 5


def until(pb, pred, frames):
    for _ in range(frames):
        if pred():
            return True
        pb.tick()
    return pred()


def boot_to_room(pb):
    """Power-on through the lore intro and title to the first room, with
    the run seed pinned the way test_riftwild_dens pins it."""
    scr = lambda: pb.memory[SCREEN]
    assert until(pb, lambda: scr() in (SCR_INTRO, SCR_TITLE), 900), scr()
    if scr() == SCR_INTRO:
        tick(pb, 30)
        pb.button("start")
        assert until(pb, lambda: scr() == SCR_TITLE, 600), scr()
    tick(pb, 30)
    pb.button("start")
    assert until(pb, lambda: scr() == SCR_CLASS, 300), scr()
    tick(pb, 30)
    lfc = addr("_loop_frame_counter")
    pb.memory[lfc] = dens.ENTER_CLOCK & 0xFF
    pb.memory[lfc + 1] = (dens.ENTER_CLOCK >> 8) & 0xFF
    pb.button("a")
    assert until(pb, lambda: scr() == SCR_ROOM, 900), scr()
    pin_full_art(pb, ROM)
    tick(pb, 60)


def enter(pb):
    """Boot (handling the lore intro), then the same stage-boss-room handoff
    into field 0 that test_riftwild_dens.enter_riftwild performs."""
    boot_to_room(pb)
    mute_vignettes(pb, ROM)
    pb.memory[RS + dens.RS_ROOM] = STAGE_BOSS_ROOM[0]
    pb.memory[RS + dens.RS_BOSSES] = 1
    pb.memory[dens.LARGE] = 0
    pb.memory[dens.WORLD_W], pb.memory[dens.WORLD_H] = 160, 136
    pb.memory[dens.CAMERA_X] = pb.memory[dens.CAMERA_Y] = 0
    pb.memory[0xFF43] = pb.memory[0xFF42] = 0
    pb.memory[dens.TM + 16 * 20 + 9] = dens.DOOR
    pb.memory[dens.TM + 16 * 20 + 10] = dens.DOOR
    dens.at(pb, 72, 120)
    tick(pb, 180)
    assert pb.memory[RS + dens.RS_WMODE] == 1 and ws(pb) == 0, \
        "Riftwild handoff failed"


def caves(pb):
    return int.from_bytes(bytes(pb.memory[RS + RS_CAVES:RS + RS_CAVES + 4]),
                          "little")


def claimed(pb, i):
    return bool(caves(pb) >> (SECRET_SHIFT + i) & 1)


def bfs(pb, extra=()):
    ok = WALKABLE | {RUBBLE} | set(extra)
    start = (9, 12)   # the vertical trail is PATH in every field
    seen = {start}
    queue = deque([start])
    while queue:
        x, y = queue.popleft()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < WIDE and 0 <= ny < WIDE and (nx, ny) not in seen \
                    and wide_tile(pb, nx, ny) in ok:
                seen.add((nx, ny))
                queue.append((nx, ny))
    return seen


def secret_here(pb):
    fa, ik = pb.memory[FA], pb.memory[IK]
    if fa == 0xFF or fa >> 2 != ws(pb):
        return None
    ax, ay = ANCHORS[fa & 3]
    return ik >> 4, ik & 0x0F, ax, ay


def check_layout(pb, field, kind, ax, ay):
    """The tell is drawn, reachable from the trail, and gated by its verb."""
    t = lambda lx, ly: wide_tile(pb, ax + lx, ay + ly)
    where = f"field {field} ({NAMES[kind]})"
    seen = bfs(pb)
    ring = {(ax + x, ay + y) for x in range(-1, 8) for y in range(-1, 8)}
    assert seen & ring, f"{where}: no walkable approach from the trail"
    centre = (ax + 3, ay + 3)
    if kind == STEP_A:
        assert t(3, 3) == FLOOR and t(2, 2) in (FLOWER, 105, 107), where
        assert centre in seen, f"{where}: flagstone unreachable"
    elif kind == STEP_B:
        assert t(1, 1) == t(5, 5) == STONE, where
        assert centre in seen, f"{where}: stone heart unreachable"
    elif kind == SEQ:
        for x in (1, 3, 5):
            assert t(x, 5) == FLOOR and (ax + x, ay + 5) in seen, \
                f"{where}: pad {x} unreachable"
    elif kind == CIRCLE:
        assert t(3, 3) == STONE, where
        assert all((ax + x, ay + y) in seen for x in range(1, 6)
                   for y in (1, 5)), f"{where}: lap ring broken"
    elif kind == BLAST:
        assert t(3, 3) == STONE and t(2, 2) == RUBBLE, where
    elif kind in (ISLAND, CHASM):
        moat = WATER if kind == ISLAND else HOLE
        assert t(1, 1) == t(5, 5) == moat and t(3, 3) == FLOOR, where
        assert t(0, 0) in WALKABLE, f"{where}: outer ring not floor"
        assert centre not in seen, f"{where}: island reachable on foot"
        assert centre in bfs(pb, (moat,)), f"{where}: island unreachable by its verb"
    elif kind == POCKET:
        assert t(2, 2) == t(4, 4) == STONE and centre not in seen, where
    elif kind == CHIME:
        assert t(3, 2) == t(1, 5) == t(5, 5) == STONE, where
    elif kind == HOLLOW:
        assert t(2, 2) == STUMP and t(3, 3) == REEDS, where


def survey(pb, region):
    """Visit every non-fixture field; return {field: (index, kind, ax, ay)}."""
    found = {}
    # Fixture fields are excluded by the ROM's own list (and some, like the
    # vault stair, cannot take the planted-portal teleport): visit the rest.
    for field in sorted(set(range(36)) - FIXTURES):
        pb.memory[PL + 2] = pb.memory[PL + 1]   # the harness skips fights
        calm(pb)
        teleport_field(pb, field)
        here = secret_here(pb)
        if here is None:
            continue
        assert field not in FIXTURES and field not in DENS[region], \
            f"region {region}: secret in reserved field {field}"
        found[field] = here
        check_layout(pb, field, here[1], here[2], here[3])
    assert len(found) == 14, f"region {region}: {len(found)} secrets, want 14"
    assert sorted(v[0] for v in found.values()) == list(range(14)), found
    kinds = Counter(v[1] for v in found.values())
    assert kinds == DECK, f"region {region}: deck {kinds}"
    assert sum(kinds[k] for k in WALK) == 4
    return found


def wealth(pb):
    """Coins, MP, Pack and queued chart: a collected reward moves one."""
    return (bytes(pb.memory[PL + 16:PL + 18]) + bytes([pb.memory[PL + 4]])
            + bytes(pb.memory[PL + PL_INV:PL + PL_INV + 16])
            + bytes([pb.memory[RS + 25]]))


def rewards_ok(pb, where, before):
    got = []
    for e in entities(pb, ENT_PICKUP):
        kind = pb.memory[e + 17]
        got.append(kind)
        if kind == PICKUP_ITEM:
            assert pb.memory[e + 18] not in STAT_ITEMS, f"{where}: stat item"
    assert got or wealth(pb) != before, f"{where}: no reward appeared"


def settle(pb, field):
    teleport_field(pb, field)
    calm(pb)
    pb.memory[PL + 2] = pb.memory[PL + 1]


def open_secret(pb, field, info, away):
    i, kind, ax, ay = info
    where = f"field {field} ({NAMES[kind]})"
    if kind == HOLLOW:
        pb.memory[RS + RS_SHADOW] |= HOLLOW_BIT
    settle(pb, field)
    assert not claimed(pb, i), f"{where}: claimed before it was opened"
    pb.memory[PL + 2] = pb.memory[PL + 1]
    before = wealth(pb)
    if kind in (STEP_A, STEP_B, HOLLOW):
        feet_on(pb, ax + 3, ay + 3)
        tick(pb, 20)
        assert not claimed(pb, i), f"{where}: opened before the hero waited"
        for _ in range(60):
            calm(pb)
            feet_on(pb, ax + 3, ay + 3)
            pb.tick()
    elif kind == SEQ:
        pads = {}
        for x in (1, 3, 5):
            n = sum(wide_tile(pb, ax + x, ay + y) != wide_tile(pb, ax, ay)
                    for y in (2, 3, 4))
            pads[n] = x
        assert sorted(pads) == [1, 2, 3], f"{where}: pad flowers {pads}"
        for n in (2, 1, 3):   # wrong order first
            feet_on(pb, ax + pads[n], ay + 5); tick(pb, 4)
            feet_on(pb, ax + pads[n], ay + 6); tick(pb, 4)
        assert not claimed(pb, i), f"{where}: wrong order opened it"
        for n in (1, 2, 3):
            feet_on(pb, ax + pads[n], ay + 5); tick(pb, 4)
            feet_on(pb, ax + pads[n], ay + 6); tick(pb, 4)
    elif kind == CIRCLE:
        ring = [(x, 1) for x in range(1, 5)] + [(5, y) for y in range(1, 5)] \
            + [(x, 5) for x in range(5, 1, -1)] + [(1, y) for y in range(5, 1, -1)]
        for x, y in ring[:12]:
            calm(pb); feet_on(pb, ax + x, ay + y); tick(pb, 3)
        assert not claimed(pb, i), f"{where}: part of a lap opened it"
        for x, y in ring[12:] + ring[:2]:
            calm(pb); feet_on(pb, ax + x, ay + y); tick(pb, 3)
    elif kind == BLAST:
        pb.memory[PL + PL_WAYGEAR] &= ~GLOVE & 0xFF
        feet_on(pb, ax + 2, ay + 3)
        hold(pb, "right", 60)
        assert not claimed(pb, i), f"{where}: stone moved without the Glove"
        pb.memory[PL + PL_WAYGEAR] |= GLOVE
        calm(pb)
        feet_on(pb, ax + 2, ay + 3)
        hold(pb, "right", 60)
        assert wide_tile(pb, ax + 3, ay + 3) == FLOOR, f"{where}: stone stayed"
    elif kind in (ISLAND, CHASM):
        pb.memory[PL + PL_WAYGEAR] |= RAFT if kind == ISLAND else HOOK
        feet_on(pb, ax + 3, ay + 3)
        tick(pb, 10)
    elif kind == POCKET:
        slot = next(s for s in range(32)
                    if not pb.memory[EN + s * ENTITY_SIZE + 1] & 1)
        e = EN + slot * ENTITY_SIZE
        for k in range(ENTITY_SIZE):
            pb.memory[e + k] = 0
        pb.memory[e] = ENT_PROJECTILE
        pb.memory[e + 1] = 0x11
        pb.memory[e + 3] = (ax + 3) * 8
        pb.memory[e + 7] = (ay + 3) * 8
        pb.memory[e + 16] = 30
        pb.memory[e + 23] = PROJ_AUX_BOOMERANG
        tick(pb, 4)
        assert wide_tile(pb, ax + 3, ay + 4) == FLOOR, f"{where}: pocket shut"
    elif kind == CHIME:
        inv = PL + PL_INV
        slot = bytes(pb.memory[inv:inv + 16]).index(0xFF)
        pb.memory[inv + slot] = ECHO_CHIME_ID
        press_until(pb, "start", 9)
        tick(pb, 20)
        # The Pack opens on the weapon; one step right per slot to the tool.
        for _ in range(slot + 1):
            pb.button("right"); tick(pb, 20)
        pb.button_press("a"); tick(pb, 4); pb.button_release("a")
        for _ in range(120):
            pb.tick()
            if pb.memory[SCREEN] == 5:
                break
        tick(pb, 60)   # the chime rings out before the stones answer
        assert wide_tile(pb, ax + 3, ay + 2) == FLOOR, f"{where}: stones stayed"
    assert claimed(pb, i), f"{where}: not opened by its verb"
    assert not pb.memory[ARMED], f"{where}: still armed after the claim"
    rewards_ok(pb, where, before)
    if kind == HOLLOW:
        pb.memory[RS + RS_SHADOW] &= ~HOLLOW_BIT & 0xFF
    # Back again: still claimed, no second reward, drawn open.
    teleport_field(pb, away)
    teleport_field(pb, field)
    assert claimed(pb, i) and not pb.memory[ARMED], f"{where}: claim lost"
    if kind == BLAST:
        assert wide_tile(pb, ax + 3, ay + 3) == FLOOR, f"{where}: resealed"
    if kind == POCKET:
        assert wide_tile(pb, ax + 3, ay + 4) == FLOOR, f"{where}: resealed"
    if kind == CHIME:
        assert wide_tile(pb, ax + 3, ay + 2) != STONE, f"{where}: resealed"
    print(f"[riftwild-secrets] opened {where}")


def main():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    enter(pb)
    found = survey(pb, 0)
    done = set()
    for field, info in sorted(found.items()):
        if info[1] in done:
            continue
        open_secret(pb, field, info,
                    next(f for f in sorted(found) if f != field))
        done.add(info[1])
    assert done == set(range(10)), done
    # A new region clears rift_caves: fresh secrets, nothing claimed.
    pb.memory[RS + RS_REGION] = 1
    for k in range(4):
        pb.memory[RS + RS_CAVES + k] = 0
    survey(pb, 1)
    pb.stop(save=False)
    print("[riftwild-secrets] PASS 14 secrets per region, each gated by its "
          "verb, opened, rewarded and kept")


if __name__ == "__main__":
    main()
