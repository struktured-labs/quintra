#!/usr/bin/env python3
"""The puzzle rooms and Hexa's hatchlings lodge in boss_overlay safely.

boss_overlay.h lends the block's idle bytes to the Prism Toggle's class map
(PRISM), the Sun Lattice's beams (LATTICE) and Hexa Dragmar's hatchlings
(BROOD). check_boss_overlay.py proves the layout and who may name each table;
this proves on the live ROM that nobody else writes them, and that none of
them trusts what it finds:

  * as each puzzle room starts to be built, the whole block is junk and the
    host's live flag and Bogheart's are up, as if both fights had been left
    standing (no door lets a hero do that): the build takes hers down, his does
    nothing here, and the room is the one a fresh boot makes;
  * in either room, for ten seconds, only its own ranges are written;
  * the other way round, Briar's arena is built on a block full of junk: her
    hedge stands only where her trail runs;
  * in Hexa's sanctum, with junk in the block, a fresh hatchling shows its idle
    face, and of the block only BROOD and the FLOOR patches are written.

  uv run --with pyboy --with pillow --with numpy python scripts/test_overlay_lodgers.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import test_hexa_brood_art as brood  # noqa: E402
import test_hexa_dragmar as hexa  # noqa: E402
import test_boss_identity as tbi  # noqa: E402
import test_puzzle_overlay as pz  # noqa: E402
from test_boss_identity import PL, addr, enter_boss  # noqa: E402
from test_boss_overlay import BLOCK, FLAGS, OFF, SIZE  # noqa: E402
from test_stage_archetypes import (ROM, boot_to_stage, enter_cell, select_rom_topology,  # noqa: E402
                                   symbol_addresses)

JUNK = 0xA5
BR_STAYS = 5      # bog_roots.h: a strand of Bogheart's web lies
PRISM = range(OFF["BOV_PRISM_CLASS"], OFF["BOV_PRISM_CLASS"] + 132)
LATTICE = range(OFF["BOV_LATTICE_H"], OFF["BOV_LATTICE_V"] + pz.SL_BITS)
BROOD = range(OFF["BOV_BROOD_HP"], OFF["BOV_BROOD_HURT"] + 32)
FLOOR = range(OFF["BOV_FLOOR_TX"], OFF["BOV_FLOOR_PAINTED"] + 4)
# room: (cell, what must equal a fresh boot's, the ranges it owns)
ROOMS = {
    "prism": (pz.PRISM_CELL, ("class", "tiles"), (PRISM,)),
    "sun": (pz.SUN_CELL, ("overlay", "beam_h", "beam_v", "sl_x", "sl_y", "sl_kind", "sl_n", "tiles"),
            (PRISM, LATTICE)),
}


def block(m):
    return bytes(m[BLOCK + i] for i in range(SIZE))


def junk(m, but=()):
    for i in range(SIZE):
        if not any(i in r for r in but):
            m[BLOCK + i] = JUNK


def only(m, own, what):
    bad = [i for i, v in enumerate(block(m)) if v != JUNK and not any(i in r for r in own)]
    assert not bad, f"{what}: bytes {bad[:8]} of the block were written by someone else"


def briar():
    pb, boss = enter_boss(1, keep_open=True)
    for _ in range(300):
        pb.memory[PL + 15] = 60
        pb.memory[boss + 14] = max(pb.memory[boss + 14], 40)
        pb.tick()
    assert pb.memory[FLAGS["SERPENT"]], "Briar's fight is not live"
    return pb, boss


def rooms(fresh):
    addrs = symbol_addresses(ROM)
    build = addr("_room_apply_world_arena")
    for name, (cell, keys, own) in ROOMS.items():
        select_rom_topology(ROM)
        pb, _ram, _entry = boot_to_stage(ROM, addrs, pz.STAGE, "normal", 0)
        m, built = pb.memory, []

        def spoil(_ctx):
            built.append(1)
            junk(m)
            m[FLAGS["SERPENT"]] = m[addr("_serpent_body_dirty")] = 1
            m[FLAGS["ROOTS"]] = BR_STAYS
            m[addr("_br_n")] = m[addr("_br_drawn")] = 20
        pb.hook_register(build >> 16, build & 0xFFFF, spoil, None)
        enter_cell(pb, addrs, pz.STAGE, pz.SEED, cell)
        pb.tick(120)
        assert built, f"{name}: the room was built without room_apply_world_arena"
        # Bogheart's flag has no say outside his arena: it must do no harm.
        up = [k for k, a in FLAGS.items() if m[a] and k != "ROOTS"]
        assert not up, f"{name}: {up} still live in a puzzle room"
        pz.compare(f"{name} on junk", pz.state(pb), fresh[name], keys)
        junk(m, own)
        for f in range(600):
            m[PL + 15] = 60
            m[PL + 2] = m[PL + 1]
            if f % 40 == 0:
                pb.button("a")
            pb.tick()
        only(m, own, name)
        pb.stop(save=False)
    print("ok   both puzzle rooms, built over junk with Briar's flag up: as from a fresh boot; "
          "nobody else writes the block")


def host_again():
    """Her arena, built over junk: every live cell is one her trail runs through."""
    real, m = tbi.PyBoy, None

    class Junked(real):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            build = addr("_room_apply_world_arena")
            self.hook_register(build >> 16, build & 0xFFFF, lambda _c: junk(self.memory), None)
    tbi.PyBoy = Junked
    try:
        pb, _ = briar()
    finally:
        tbi.PyBoy = real
    m = pb.memory
    xs, ys = (OFF[f"BOV_SERPENT_TAIL_{k}"] for k in "XY")
    trail = {(m[BLOCK + xs + i] >> 3, m[BLOCK + ys + i] >> 3) for i in range(ys - xs)}
    near = {(x + a, y + b) for x, y in trail for a in range(-1, 3) for b in range(-1, 3)}
    live = [(x, y) for y in range(17) for x in range(32)
            if m[BLOCK + OFF["BOV_SERPENT_LIVE"] + y * 4 + (x >> 3)] >> (x & 7) & 1]
    assert live, "her hedge has no live cell"
    stray = [c for c in live if c not in near]
    assert not stray, f"her hedge has cells off her trail: {stray[:6]}"
    pb.stop(save=False)
    print(f"ok   Briar's arena over junk: {len(live)} live cells, all on her trail")


def hatchlings():
    pb = hexa.qualified_sanctum()
    m = pb.memory
    junk(m)
    m[FLAGS["ROOTS"]] = BR_STAYS                # as if Bogheart had just been fought
    m[addr("_br_n")] = m[addr("_br_drawn")] = 20
    seen, looks = set(), 0
    for f in range(4000):
        hexa.hold_safe(pb)
        pb.tick()
        for b, limb in brood.broods(pb):
            tile = m[b + 12]
            assert tile in (brood.IDLE[limb], brood.HURT[limb]), f"limb {limb}: tile {tile}"
            if b not in seen:
                seen.add(b)
                looks = f
            assert tile == brood.IDLE[limb], f"limb {limb}: a hurt face, and nothing hit it (frame {f})"
        if len(seen) >= 2 and f > looks + 200:
            break
    assert len(seen) >= 2, "no hatchlings came"
    only(m, (BROOD, FLOOR), "Hexa's sanctum")
    written = [i for i in BROOD if m[BLOCK + i] != JUNK]
    assert written, "the hatchlings' tables were never written"
    pb.stop(save=False)
    print(f"ok   {len(seen)} hatchlings over junk: idle faces, {len(written)} BROOD bytes written, no other")


def main():
    fresh = {name: pz.boot([cell])[0] for name, (cell, _k, _o) in ROOMS.items()}
    rooms(fresh)
    host_again()
    hatchlings()
    print("[overlay-lodgers] PASS")


if __name__ == "__main__":
    main()
