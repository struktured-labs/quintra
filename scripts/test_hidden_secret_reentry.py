#!/usr/bin/env python3
"""#437: an opened hidden-secret mouth survives leaving and re-entering.

Before the fix, puzzle_prepare_room() returned early once the stage's hidden
secret bit was set, so a shoved cairn's north mouth vanished as soon as the
hero left through an ordinary door. The first disguised cache is where the
Road Echo is discovered, and Hexa's best ending needs that discovery, so a
wrong door could soft-lock the best ending.

Live-ROM contract (real seeded rooms, real door transitions):
  1. PUSH: shove the disguised cairn, leave by the graph return door without
     entering the cache, come back. The 2-tile mouth at (6,0)-(7,0) is still
     BGT_DOOR with secret_door_* set; the cairn is not put back.
  2. Walking through that restored mouth still enters the cache and runs
     companion_discover() when the Road Echo is not yet discovered, and the
     revisit generates no loot hoard (anti-farm).
  3. SHOT: a room whose bit is already set regenerates with its seed-derived
     wall pair open.
  4. #443: each secret court owns a distinct bit. With an earlier court's bit
     set (the same seeded slot), this court stays armed and closed; with its
     own assigned bit set, it restores.
"""
from test_boss_identity import addr, put16
from test_stage_archetypes import (
    EN, PL, RS, TM, STAGE_START, dungeon_predecessor, dungeon_size,
    generated_room, is_ordinary_cell, wait_for_generated_room,
)
from make_stage_states import cross_graph_edge

ENTITY_SIZE = 28
ENT_ENEMY, ENT_PICKUP = 2, 3
PICKUP_COMPANION = 23
BGT_DOOR = 3
KIND = addr("_room_hidden_secret_kind")
RESTORED = addr("_room_hidden_secret_restored")
SPENT = addr("_secret_vault_spent")
SDX = addr("_secret_door_x")
SDY = addr("_secret_door_y")
SDX2 = addr("_secret_door_x2")
SDY2 = addr("_secret_door_y2")
RS_SECRET_PENDING = 13
RS_DUNGEON_PHASE = 28
RS_COMPANION = 51
COMPANION_DISCOVERED_BIT = 0x80
RESERVED = {2, 5, 8, 11, 15, 17, 23}
DIRS = ("up", "right", "down", "left")


def room_seed(seed, room_counter):
    # Stage-0 biome id is 0 (see archetype_sample_cell).
    return (seed ^ ((room_counter * 0x9E3779B9) & 0xFFFFFFFF)) & 0xFFFFFFFF


def secret_slot(seed, cell, stage=0):
    """#443: the dungeon's secret cells take their seeded slot in cell order,
    or the next free one; None once all four are owned (hidden_secret_slot.c)."""
    used = 0
    for c in range(dungeon_size(stage)):
        rs = room_seed(seed, STAGE_START[stage] + c)
        if c in RESERVED or ((rs >> 16) & 31) > 2:
            continue
        slot = (rs >> 24) & 3
        for _ in range(4):
            if not used & (1 << slot):
                break
            slot = (slot + 1) & 3
        if used & (1 << slot):
            if c == cell:
                return None
            continue
        used |= 1 << slot
        if c == cell:
            return slot
    return None


def secret_bit(seed, cell):
    return 1 << (3 + secret_slot(seed, cell))


def seeded_bit(rseed):
    """The pre-#443 bit: straight from the room seed."""
    return 1 << (3 + ((rseed >> 24) & 3))


def wall_pair(rseed):
    top = (rseed >> 24) & 0xFF
    if rseed & 0x200000:
        y = 2 + top % 5 + (9 if rseed & 0x100000 else 0)
        return (0, y, 0, y + 1)
    x = 2 + top % 6 + (10 if rseed & 0x100000 else 0)
    return (x, 0, x + 1, 0)


def find_secret(kind, base, skip=()):
    """First (seed, cell) whose ordinary court hides ``kind`` (1 shot, 3 push)."""
    size = dungeon_size(0)
    for step in range(4096):
        seed = (base + step * 0x10001) & 0xFFFFFFFF
        for cell in (4, 6, 10, 12, 13, 14, 16, 18, 20, 22):
            if cell >= size - 3 or cell in RESERVED or (seed, cell) in skip:
                continue
            rs = room_seed(seed, STAGE_START[0] + cell)
            if ((rs >> 16) & 31) + 1 != kind:
                continue
            if kind == 1 and rs & 0x200000:
                continue  # keep the north-wall variant: simple, visible pair
            if is_ordinary_cell(0, seed, cell):
                return seed, cell
    raise AssertionError(f"no seed hides kind {kind}")


def tile(pb, x, y):
    return pb.memory[TM + y * 20 + x]


def kill_enemies(pb):
    for i in range(32):
        ep = EN + i * ENTITY_SIZE
        if pb.memory[ep] == ENT_ENEMY:
            pb.memory[ep] = pb.memory[ep + 1] = 0


def pickup_kinds(pb):
    """ai_data[0] of every live pickup entity (entity byte 17)."""
    return [pb.memory[EN + i * ENTITY_SIZE + 17] for i in range(32)
            if pb.memory[EN + i * ENTITY_SIZE] == ENT_PICKUP
            and pb.memory[EN + i * ENTITY_SIZE + 1]]


def cross(pb, direction, target_counter, label):
    kill_enemies(pb)
    cross_graph_edge(pb, PL, TM, direction)
    for _ in range(180):
        pb.tick()
        if pb.memory[RS + 1] == target_counter:
            break
    pb.button_release(direction)
    assert pb.memory[RS + 1] == target_counter, (
        f"{label}: door {direction} did not reach room {target_counter} "
        f"(now {pb.memory[RS + 1]})")
    wait_for_generated_room(pb)
    kill_enemies(pb)


def mouth(pb):
    return (pb.memory[SDX], pb.memory[SDY], pb.memory[SDX2], pb.memory[SDY2])


def push_leave_return():
    tried = set()
    for _attempt in range(4):
        seed, cell = find_secret(3, 0x437A0001, tried)
        tried.add((seed, cell))
        target = STAGE_START[0] + cell
        source_local, dir_id = dungeon_predecessor(
            cell, dungeon_size(0), seed, 0)
        source = STAGE_START[0] + source_local
        pb = generated_room(0, seed, local_room=cell, keep_running=True)
        try:
            if pb.memory[KIND] != 3:
                # An enemy owned the court centre, so this seed declined the
                # optional cairn. Try the next hidden-push court.
                continue
            bit = secret_bit(seed, cell)
            assert not pb.memory[RS + RS_DUNGEON_PHASE] & bit
            kill_enemies(pb)
            # Shove the 2x2 cairn north (the established ten-frame push).
            put16(pb, PL + 9, 48)
            put16(pb, PL + 11, 64)
            pb.button_press("up")
            for _ in range(40):
                pb.tick()
                if pb.memory[KIND] == 0:
                    break
            pb.button_release("up")
            assert pb.memory[KIND] == 0, "cairn shove did not reveal the cache"
            assert tile(pb, 6, 0) == tile(pb, 7, 0) == BGT_DOOR
            assert pb.memory[RS + RS_DUNGEON_PHASE] & bit
            for _ in range(10):
                pb.tick()

            # Leave by the ordinary return door, never entering the cache.
            back = DIRS[(dir_id + 2) & 3]
            cross(pb, back, source, "leave")
            assert pb.memory[RS + RS_SECRET_PENDING] == 0
            # ...and come straight back.
            cross(pb, DIRS[dir_id], target, "return")

            assert pb.memory[KIND] == 0, "unsolved cairn was put back"
            assert pb.memory[RESTORED] == 1, "revisit did not restore mouth"
            assert tile(pb, 6, 0) == tile(pb, 7, 0) == BGT_DOOR, (
                f"#437 mouth vanished after leave/return: "
                f"({tile(pb, 6, 0)}, {tile(pb, 7, 0)})")
            assert mouth(pb) == (6, 0, 7, 0), f"secret_door_* = {mouth(pb)}"

            # The Road Echo is still undiscovered on this path: walk in.
            pb.memory[RS + RS_COMPANION] &= 0xFF ^ COMPANION_DISCOVERED_BIT
            kill_enemies(pb)
            put16(pb, PL + 9, 48)
            put16(pb, PL + 11, 0)
            pb.button_press("up")
            for _ in range(180):
                pb.tick()
                if pb.memory[RS + RS_SECRET_PENDING] == 2:
                    break
            pb.button_release("up")
            assert pb.memory[RS + RS_SECRET_PENDING] == 2, (
                "restored mouth is not enterable")
            assert pb.memory[RS + RS_COMPANION] & COMPANION_DISCOVERED_BIT, (
                "walking into the restored mouth did not discover the companion")
            for _ in range(60):
                pb.tick()
            assert pb.memory[SPENT] == 0, "vault-spent flag leaked"
            loot = pickup_kinds(pb)
            assert PICKUP_COMPANION in loot, (
                f"Road Echo not staged in the revisited vault: {loot}")
            loot.remove(PICKUP_COMPANION)
            assert not loot, f"revisited vault respawned its hoard: {loot}"
            return seed, cell
        finally:
            pb.stop(save=False)
    raise AssertionError("no hidden-push court kept its cairn")


def shot_restored():
    seed, cell = find_secret(1, 0x437B0001)
    rs = room_seed(seed, STAGE_START[0] + cell)
    expected = wall_pair(rs)
    seen = {}

    def probe(pb, _tiles):
        seen["kind"] = pb.memory[KIND]
        seen["restored"] = pb.memory[RESTORED]
        seen["mouth"] = mouth(pb)
        x, y, x2, y2 = expected
        seen["tiles"] = (tile(pb, x, y), tile(pb, x2, y2))

    generated_room(0, seed, local_room=cell, probe=probe,
                   dungeon_phase=secret_bit(seed, cell))
    assert seen["kind"] == 0, seen
    assert seen["restored"] == 1, seen
    assert seen["mouth"] == expected, (seen, expected)
    assert seen["tiles"] == (BGT_DOOR, BGT_DOOR), seen
    return seed, cell


def shared_bit_collision():
    """#443: an earlier secret cell owning this court's seeded bit must not
    open it; the court has its own bit, and that one does restore it."""
    stage = 2                     # Ember Depths (any stage has such pairs)
    size = dungeon_size(stage)
    tried = 0
    for step in range(20000):
        seed = (0x443C0001 + step * 0x10001) & 0xFFFFFFFF
        # Only fixed cell pairs can share a seeded slot (the per-cell seed
        # offset is a constant XOR); on stage 3 they are (3,14) and (10,21).
        # Stage 1's only pair, (7,18), never hosts two real secrets.
        for cell in range(1, size - 3):   # not the boss approach
            if cell in RESERVED:
                continue
            rs = room_seed(seed, STAGE_START[stage] + cell)
            roll = (rs >> 16) & 31
            if roll > 2 or roll == 2:
                continue          # SHOT/WALK: no enemy can decline them
            mine = secret_slot(seed, cell, stage)
            old = seeded_bit(rs)
            if mine is None or (1 << (3 + mine)) == old:
                continue          # no collision on this seed
            if not is_ordinary_cell(stage, seed, cell):
                continue
            expected = wall_pair(rs)
            seen = {}

            def probe(pb, _tiles):
                seen["kind"] = pb.memory[KIND]
                seen["restored"] = pb.memory[RESTORED]
                x, y, x2, y2 = expected
                seen["tiles"] = (tile(pb, x, y), tile(pb, x2, y2))

            generated_room(stage, seed, local_room=cell, probe=probe, dungeon_phase=0)
            tried += 1
            if seen["kind"] != roll + 1:
                # A mission, merchant or Rime cell on this seed: no secret.
                assert tried < 40, "no colliding cell actually hosted a secret"
                continue
            generated_room(stage, seed, local_room=cell, probe=probe, dungeon_phase=old)
            assert seen["restored"] == 0 and seen["kind"] == roll + 1, (
                f"#443: another cell's bit {old:#x} opened unsolved cell {cell} "
                f"(seed {seed:#x}): {seen}")
            mine_bit = 1 << (3 + mine)
            generated_room(stage, seed, local_room=cell, probe=probe, dungeon_phase=mine_bit)
            assert seen["restored"] == 1 and seen["kind"] == 0, (
                f"own bit {mine_bit:#x} did not restore cell {cell}: {seen}")
            assert seen["tiles"] == (BGT_DOOR, BGT_DOOR), seen
            return seed, cell
    raise AssertionError("no stage-3 seed with a shared hidden-secret bit")


def main():
    collide = shared_bit_collision()
    push = push_leave_return()
    shot = shot_restored()
    print(f"[hidden-secret-reentry] PASS push mouth survives leave/return "
          f"and still discovers the Road Echo with no re-loot "
          f"(seed={push[0]:#x} cell={push[1]}); shot mouth restored "
          f"(seed={shot[0]:#x} cell={shot[1]}); a shared seeded bit no "
          f"longer opens another court (seed={collide[0]:#x} cell={collide[1]})")


if __name__ == "__main__":
    main()
