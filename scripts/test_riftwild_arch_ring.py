#!/usr/bin/env python3
"""A Riftwild portal stands in a clearing, on every seed (#900).

A woken gate arch, the vault and the stair cave put a portal at tile
(10, 8) of their field. Terrain used to run into it: on gate field 21 the
Riverplain stream sat flush against the arch's east side, so the arch read
as sitting on a riverbank and the aligned cell beside it could not be
stood on. riftwild_terrain.c now routes that stream past the arch, and
riftwild_arch.c keeps the 3x3 ring around the portal walkable ground.

For every portal field (stairs 5, vault 30, gates 8/21/34 while woken),
under SEEDS run seeds each, this checks on the live ROM that:
  * the portal is at (10, 8);
  * all eight ring cells are walkable ground (the cart's own walkable
    tiles, not water, trees, crags, reeds or sinkholes);
  * gate 21 keeps its Riverplain stream: water is still painted on the
    field, so the stream was routed around the arch, not deleted.
"""
from test_riftwild_dens import (
    RS, RS_BOSSES, WALKABLE, calm, enter_riftwild, teleport_field, wide_tile,
    ws,
)
from pyboy import PyBoy
from test_overworld import exit_at
import test_riftwild_dens as D

RS_SEED = 2                   # run_state.run_seed (u32)
RS_FLAGS = 47                 # run_state.riftwild_flags
GUARD_BITS = (0x04, 0x08, 0x10)
GATES = (8, 21, 34)           # regional_gate_screen
PORTAL_FIELDS = (5, 30)       # stair cave, vault
ARCH = (10, 8)
WATER = 97
SEEDS = 12


def set_seed(pb, seed):
    for i in range(4):
        pb.memory[RS + RS_SEED + i] = (seed >> (8 * i)) & 0xFF


def wake_gate(pb, gate):
    """Make `gate` the woken arch: its region step, with its guard down."""
    step = GATES.index(gate)
    pb.memory[RS + RS_BOSSES] = step + 1
    pb.memory[RS + RS_FLAGS] |= GUARD_BITS[step]


def check_field(pb, field, seed):
    ax, ay = ARCH
    assert wide_tile(pb, ax, ay) == D.PORTAL, (
        f"field {field} seed {seed:#x}: no portal at {ARCH} "
        f"(tile {wide_tile(pb, ax, ay)})")
    blocked = [((x, y), wide_tile(pb, x, y))
               for y in range(ay - 1, ay + 2) for x in range(ax - 1, ax + 2)
               if (x, y) != ARCH and wide_tile(pb, x, y) not in WALKABLE]
    assert not blocked, (
        f"field {field} seed {seed:#x}: terrain in the arch's ring {blocked}")


# How each portal field is built: teleport_field's planted portal would fire
# the gate's own threshold (entering its dungeon) or the vault's return, so
# these fields are entered the ordinary way, through a neighbour's exit, as
# test_regional_riftwild.py walks them. The vault is reached by its stairs.
ENTRY = {
    8: (14, 72, 0),       # north from 14
    21: (20, 232, 60),    # east from 20
    34: (33, 232, 60),    # east from 33
    5: (4, 232, 60),      # east from 4
}


def visit(pb, field):
    """Build `field` through its ordinary entry; return the field built."""
    if field == 30:
        # Field 5's portal is its staircase down to the vault.
        teleport_field(pb, 4)
        exit_at(pb, 232, 60)
        assert ws(pb) == 5, f"walked to {ws(pb)}, not the stair cave 5"
        calm(pb)
        D.at(pb, 72, 60)
        pb.memory[D.TM + 8 * 20 + 10] = D.PORTAL
        D.at(pb, 10 * 8 - 8, 8 * 8 - 12)
        D.tick(pb, 150)
    else:
        source, x, y = ENTRY[field]
        teleport_field(pb, source)
        exit_at(pb, x, y)
    assert ws(pb) == field and pb.memory[D.WORLD_W] == 248, (
        f"entering {field} built field {ws(pb)}")
    return field


def has_water(pb):
    return any(wide_tile(pb, x, y) == WATER
               for y in range(1, 30) for x in range(1, 30))


def main():
    pb = PyBoy(str(D.ROM), window="null", cgb=True)
    enter_riftwild(pb)
    checked, stream, seen = 0, 0, set()
    for n in range(SEEDS):
        seed = (0x9E3779B1 * (n + 1)) & 0xFFFFFFFF
        for field in PORTAL_FIELDS + GATES:
            set_seed(pb, seed)
            if field in GATES:
                wake_gate(pb, field)
            calm(pb)
            built = visit(pb, field)
            check_field(pb, built, seed)
            checked += 1
            seen.add(built)
            if built == 21 and has_water(pb):
                stream += 1
    assert stream == SEEDS, (
        f"gate 21 lost its Riverplain stream on {SEEDS - stream} of {SEEDS} "
        "seeds: the stream must be routed around the arch, not removed")
    pb.stop(save=False)
    print(f"[riftwild-arch-ring] PASS {checked} portal fields "
          f"({sorted(seen)} x {SEEDS} seeds): the portal "
          f"at {ARCH} has a walkable 3x3 ring; gate 21 kept its stream "
          f"{stream}/{SEEDS}")


if __name__ == "__main__":
    main()
