#!/usr/bin/env python3
"""A at a puzzle switch flips it, whatever the Will holds (#2063).

Carmelo, beta261, and recurring: with a Will tier stored, A beside a switch
fired the MAX, the MAX's blades, spins and lanes passed over the switch, and
the tier was spent on nothing. will_fire_max now leaves A to the ordinary
strike when a strikable target is in its reach (strike_guard.c).

On the live ROM, in a real Prism Toggle chamber (its orbs) and a real Sun
Lattice (its Helio Vanes), for every hero: each press form (neutral A, a
straight direction with A, a diagonal with A) from every stand beside the
target where the ordinary strike flips it with no Will stored (the control),
flips it with a tier stored too, and the tier stays stored.

  uv run --with pyboy==2.7.0 --with pillow python scripts/test_max_spares_switches.py
"""
from quintra_topology import (
    PUZZLE_PRISM_TOGGLE, PUZZLE_SUN_LATTICE, dungeon_size, mission_graph,
    puzzle_slot_kind,
)
from sun_lattice_harness import SLK_VANE, read_state, symbols
from test_stage_archetypes import NOI, ROM, addr, enter_cell
from make_stage_states import boot_to_stage, select_rom_topology, symbol_addresses

PL, TM, EN = addr("_player"), addr("_room_tilemap"), addr("_entities")
KIND, LOCKED = addr("_room_puzzle_kind"), addr("_room_puzzle_locked")
RAISED, CLASS = addr("_prism_raised"), addr("_prism_class")
SPAWNER = addr("_puzzle_spawner_state")
LIVE = addr("_will_maxfx_live")
SLOW = addr("_picsean_vortex_slow_charge")
SL = symbols(NOI)
WILL, LEVEL = 42, 48
WILL_MAX = 90
FLOOR = {1, 19, 20}
PRISM_X0, PRISM_Y0, PRISM_W, PRISM_H, KIND_ORB = 3, 4, 12, 11, 2
NAMES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")
ENTITY_SIZE = 28


def check(label, ok, detail=""):
    assert ok, f"{label}: {detail}"
    print(f"[max-spares-switches] ok   {label}{' ' + str(detail) if detail else ''}")


def put16(pb, a, v):
    pb.memory[a] = v & 0xFF
    pb.memory[a + 1] = (v >> 8) & 0xFF


def find_case(kind):
    for stage in range(9):
        for n in range(400):
            seed = (0x2063C0DE + n * 2654435761) & 0xFFFFFFFF
            for slot, role in ((0, "trial"), (1, "waystone")):
                if puzzle_slot_kind(seed, stage, slot) == kind:
                    return stage, seed, mission_graph(dungeon_size(stage), seed, stage)[role]
    raise AssertionError(f"no seed for puzzle kind {kind}")


def tile(pb, x, y):
    return pb.memory[TM + y * 20 + x] if 0 <= x < 20 and 0 <= y < 17 else 2


def stand_ok(pb, x, y):
    return all(tile(pb, x + i, y + j) in FLOOR for i in range(2) for j in range(2))


def quiet(pb):
    """No bodies to fight and none coming: the test drives the switches."""
    pb.memory[SPAWNER] = 0
    for i in range(1, 32):
        e = EN + i * ENTITY_SIZE
        if pb.memory[e] == 2:
            pb.memory[e] = pb.memory[e + 1] = 0


def targets(pb, kind):
    """(x, y, w, h, state()) for each strikable target: the state changes
    on a flip."""
    out = []
    if kind == PUZZLE_PRISM_TOGGLE:
        for r in range(PRISM_H):
            for c in range(PRISM_W):
                if pb.memory[CLASS + r * PRISM_W + c] & 3 == KIND_ORB:
                    out.append((PRISM_X0 + 2 * c, PRISM_Y0 + 2 * r, 2, 2,
                                lambda: pb.memory[RAISED]))
    else:
        for i, f in enumerate(read_state(pb, SL)):
            if f["kind"] == SLK_VANE:
                out.append((f["x"], f["y"], 1, 1,
                            lambda i=i: pb.memory[SL["_sl_ang"] + i]))
    return out


def stands(x, y, w, h):
    """(form, hero tile, keys) beside a w x h target at (x, y)."""
    # The hero is 2x2 tiles: a one-tile vane lines up with either half.
    straight = tuple((dx, dy + o, k) for dx, dy, k in ((-2, 0, "right"), (w, 0, "left"))
                     for o in (0, -1)) + tuple(
        (dx + o, dy, k) for dx, dy, k in ((0, -2, "down"), (0, h, "up")) for o in (0, -1))
    diag = ((-2, -2, ("right", "down")), (w, -2, ("left", "down")),
            (-2, h, ("right", "up")), (w, h, ("left", "up")))
    for dx, dy, k in straight:
        yield "straight", (x + dx, y + dy), (k,)
        yield "neutral", (x + dx, y + dy), (k,)
    for dx, dy, k in diag:
        yield "diagonal", (x + dx, y + dy), k


def strike(pb, form, at, keys, level):
    hx, hy = at
    pb.memory[PL + WILL] = WILL_MAX if level else 0
    pb.memory[PL + LEVEL] = level
    pb.memory[SLOW] = 0
    put16(pb, PL + 9, hx * 8)
    put16(pb, PL + 11, hy * 8)
    if form == "neutral":
        # Face the target, then A alone.
        for k in keys:
            pb.button_press(k)
        pb.tick(2)
        for k in keys:
            pb.button_release(k)
        pb.tick(2)
        put16(pb, PL + 9, hx * 8)
        put16(pb, PL + 11, hy * 8)
        held = ()
    else:
        held = keys
    for k in held:
        pb.button_press(k)
    pb.tick(2)
    pb.button_press("a")
    pb.tick(6)
    pb.button_release("a")
    for k in held:
        pb.button_release(k)
    for _ in range(50):
        pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.tick()


def room(kind, label):
    stage, seed, cell = find_case(kind)
    select_rom_topology(ROM)
    addrs = symbol_addresses(ROM)
    for cid, name in enumerate(NAMES):
        pb, _ram, _e = boot_to_stage(ROM, addrs, stage, "normal", cid)
        try:
            enter_cell(pb, addrs, stage, seed, cell)
            pb.tick(60)
            check(f"{name} {label}: in the room", pb.memory[KIND] == kind and pb.memory[LOCKED],
                  f"stage {stage + 1} cell {cell}")
            seen = {}
            for x, y, w, h, state in targets(pb, kind):
                for form, at, keys in stands(x, y, w, h):
                    if not stand_ok(pb, *at):
                        continue
                    quiet(pb)
                    s0 = state()
                    strike(pb, form, at, keys, 0)
                    if state() == s0:
                        continue            # the ordinary strike misses from here
                    s1 = state()
                    strike(pb, form, at, keys, 1)
                    flipped = state() != s1
                    kept = pb.memory[PL + LEVEL] == 1
                    check(f"{name} {label}: {form} {'+'.join(keys)} at {at} -> target {x},{y}",
                          flipped and kept,
                          f"flipped {flipped}, tier kept {kept} (level {pb.memory[PL + LEVEL]})")
                    seen[form] = seen.get(form, 0) + 1
            for form in ("neutral", "straight", "diagonal"):
                check(f"{name} {label}: {form} presses tried", seen.get(form, 0) > 0, seen)
        finally:
            pb.stop(save=False)


def main():
    room(PUZZLE_PRISM_TOGGLE, "Prism Toggle orb")
    room(PUZZLE_SUN_LATTICE, "Helio Vane")
    print("[max-spares-switches] PASS A at a switch flips it and keeps the Will, every hero")


if __name__ == "__main__":
    main()
