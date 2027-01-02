#!/usr/bin/env python3
"""The blue Road Echo keeps off the Colossus shots' violet (#2080).

Carmelo, beta261: his companion turned purple from blue. A Colossus room, live
or cleared, loads the boss shots' violet into OBJ palette 3 (room_music.c),
and the blue helpers (Corvin and Picsean) wear slot 3, the crawlers' blue: in
the arena the helper and its shots drew in the boss's colour.

On the live ROM, for every hero, with a seed whose helper is blue: walked into
the Stage 1 Colossus room, the helper is out and wears a slot whose colours
are not the violet slot 3 holds there. In an ordinary Stage 1 court the
helper still wears slot 3, the blue.

  uv run --with pyboy python scripts/test_helper_colour_in_arena.py
"""
from pathlib import Path

from pyboy import PyBoy

from make_stage_states import advance_to_boss, symbol_addresses
from test_stage_archetypes import ROM, addr, enter_cell

STATES = Path(__file__).resolve().parent.parent / "tmp/stage-states"
HEROES = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
PLAYER = addr("_player")

RS, EN = addr("_run_state"), addr("_entities")
SHADOW = addr("_palette_obj_shadow")    # u16[8][4], what palette_obj_load put there
RS_COMPANION = 51
DISCOVERED = 0x80
ENT_PICKUP, PICKUP_COMPANION = 3, 23
BLUE_SLOT = 3
VIOLET = ((0, 0, 0), (10, 3, 15), (28, 8, 27), (31, 26, 31))
NAMES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")


def check(label, ok, detail=""):
    assert ok, f"{label}: {detail}"
    print(f"[helper-colour] ok   {label}{' ' + str(detail) if detail else ''}")


def who(seed, cid):
    """hero_helper_who for a run seed (not Solmar)."""
    b = seed.to_bytes(4, "little")
    mix = b[0] ^ b[2]
    mix = (mix ^ (mix >> 4) ^ (mix >> 2)) & 3
    return mix + 1 if mix >= cid else mix


def blue_seed(cid, base):
    for n in range(64):
        seed = (base + n * 0x00010003) & 0xFFFFFFFF
        if who(seed, cid) in (2, 3):
            return seed
    raise AssertionError("no blue-helper seed")


def colours(pb, slot):
    out = []
    for c in range(4):
        v = pb.memory[SHADOW + slot * 8 + c * 2] | pb.memory[SHADOW + slot * 8 + c * 2 + 1] << 8
        out.append((v & 31, (v >> 5) & 31, (v >> 10) & 31))
    return tuple(out)


def helper(pb):
    for i in range(32):
        e = EN + i * 28
        if pb.memory[e] == ENT_PICKUP and pb.memory[e + 1] & 1 \
                and pb.memory[e + 17] == PICKUP_COMPANION:
            return e
    return None


def visit(cid, seed, label, arena):
    """With the helper found and a run seed that picks a blue one, cross a
    real threshold: from the Stage 1 sanctuary checkpoint through the marked
    gate into the Colossus room (arena), or from the entry checkpoint into an
    ordinary court (enter_cell)."""
    addrs = symbol_addresses(ROM)
    pb = PyBoy(str(ROM), window="null", cgb=True)
    try:
        start = "sanctuary" if arena else "entry"
        with (STATES / f"quintra-stage-01-{start}-{HEROES[cid]}.pyboy").open("rb") as f:
            pb.load_state(f)
        pb.tick(4)
        pb.memory[RS + RS_COMPANION] |= DISCOVERED
        if arena:
            for i, byte in enumerate(seed.to_bytes(4, "little")):
                if i in (0, 2):             # the two bytes hero_helper_who reads
                    pb.memory[RS + 2 + i] = byte
            advance_to_boss(pb, addrs, 0)
        else:
            enter_cell(pb, addrs, 0, seed)
        for _ in range(60):
            pb.memory[PLAYER + 2] = pb.memory[PLAYER + 1]
            pb.tick()
        e = helper(pb)
        check(f"{NAMES[cid]} {label}: the {NAMES[who(seed, cid)]} helper is out", e is not None,
              f"seed {seed:08x}")
        return pb.memory[e + 13] & 7, colours(pb, BLUE_SLOT), colours(pb, pb.memory[e + 13] & 7)
    finally:
        pb.stop(save=False)


def main():
    for cid in range(5):
        seed = blue_seed(cid, 0x20800000 + cid * 0x3B)
        slot, slot3, worn = visit(cid, seed, "in the Colossus room", True)
        check(f"{NAMES[cid]}: slot 3 holds the boss violet there", slot3 == VIOLET, slot3)
        check(f"{NAMES[cid]}: the helper wears a slot that is not the violet",
              slot != BLUE_SLOT and worn != VIOLET, f"slot {slot} {worn}")
    seed = blue_seed(4, 0x20800000)
    slot, slot3, worn = visit(4, seed, "in an ordinary room", False)
    check("Vespine: an ordinary room keeps the helper in blue slot 3",
          slot == BLUE_SLOT and slot3 != VIOLET, f"slot {slot} {slot3}")
    print("[helper-colour] PASS the blue helper keeps off the Colossus violet, every hero")


if __name__ == "__main__":
    main()
