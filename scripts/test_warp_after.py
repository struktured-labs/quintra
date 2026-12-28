#!/usr/bin/env python3
"""After a rift ahead (#1926): the run goes on as any other.

Each hero goes through one rift, from every dungeon that can hold one.

- The dungeon is the one an ordinary Riftwild gate leads to with this seed: the
  same entrance room, tile by tile, key rooms, Law, and nothing seen, solved,
  opened or bought.
- Its sanctuary and its Colossus are there, the hero carries all three Waygear.
- After the Colossus the Riftwild is the target's region and step, its Warden not
  yet beaten, and past that Warden its gate leads on.

What lies between those points is the ordinary dungeon: a pilot does not play it.

    uv run --with pyboy python scripts/test_warp_after.py
"""
import os

from make_stage_states import (
    advance_to_boss, advance_to_riftwild, advance_to_sanctuary, boot_to_stage, riftwild_gate_screen,
    select_rom_topology, symbol_addresses,
)
from quintra_topology import STAGE_BOSS_ROOM, VILLAGE_ROOM
from test_stage_archetypes import EN, PL, ROM, RS, STAGE_START, TM, dungeon_entry_cell, dungeon_size, enter_cell
from test_warp_rift import ON, RIFT, ROOM, SCREEN, VEIL, ZONE, page, reference, run, tap
from test_warp_travel import arrive

RUNS = (("00C0FFEE", 2, 0), ("1A2B3C4D", 2, 1), ("73CF256D", 3, 2), ("73CF256D", 4, 3), ("CAFE1234", 5, 4),
        ("1A2B3C4D", 5, 0))
PORTAL = 34
# What shapes a dungeon in run_state: room, seed, dungeon bits, law, mission, shop and vaults.
SHAPE = (1, 2, 3, 4, 5, 11, 12, 13, 27, 28, 29, 31, 33, *range(36, 46), *range(53, 57), 58, 59)


def shape(m):
    return {i: m[RS + i] for i in SHAPE}, bytes(m[TM + i] & 0x7F for i in range(340))


def go(pb):
    """One frame, gates open on contact."""
    pb.memory[PL + 15] = 60
    pb.tick()


def quiet(pb):
    n = 0
    for t in range(2400):
        go(pb)
        m = pb.memory
        n = n + 1 if (m[SCREEN] == ROOM and not m[VEIL] and not m[RS + 17] and m[RS + 37] == 0xA5
                      and any(m[RS + i] for i in range(53, 57))) else 0
        if m[SCREEN] != ROOM and t % 40 == 0:
            pb.button("a", 4)                    # the stage card
        if n > 60:
            return
    raise AssertionError("no room")


def through_gate(pb, stage):
    """The marked gate of the hero's Riftwild step, its Warden beaten."""
    m = pb.memory
    m[RS + 47] |= 1 << (2 + (stage - 1) % 3)
    m[RS + 18] = riftwild_gate_screen(stage)
    for i in range(32):
        if m[EN + i * 28] == 2:
            m[EN + i * 28] = m[EN + i * 28 + 1] = 0
    m[TM + 9 * 20 + 10] = PORTAL
    m[PL + 9], m[PL + 10], m[PL + 11], m[PL + 12] = 72, 0, 60, 0


def main():
    select_rom_topology(ROM)
    addrs = symbol_addresses(ROM)
    for text, bb, hero in RUNS:
        seed = int(text, 16)
        os.environ["QUINTRA_KEEP_EXIT_CONFIRM"] = "0"
        pb, _ram, _room = boot_to_stage(ROM, addrs, bb, "normal", hero)

        def plan_anew(p, _a):                    # the seed was changed under the run
            p.memory[ON], p.memory[RS + 98] = 1, 0
        enter_cell(pb, addrs, bb, seed, reference(seed)[bb][0], 0, plan_anew)
        os.environ["QUINTRA_KEEP_EXIT_CONFIRM"] = "1"
        m = pb.memory
        target, here = m[ZONE + 5], ((m[RIFT] - 1) * 8, m[RIFT + 1] * 8)
        what = f"hero {hero}, {text}, stage {bb + 1} to {target + 1}"
        run(pb, 40)
        page(pb, "select", held=here)
        run(pb, 6, held=here)
        tap(pb, "a", 10)
        tap(pb, "a", 60)
        arrive(pb)
        os.environ["QUINTRA_KEEP_EXIT_CONFIRM"] = "0"
        assert m[PL] == hero and m[RS + 11] == target, f"{what}: hero {m[PL]}, stage {m[RS + 11] + 1}"
        assert m[PL + 44] & 7 == 7, f"{what}: Waygear {m[PL + 44]:02x}"
        got = shape(m)
        assert m[RS + 1] == STAGE_START[target] + dungeon_entry_cell(dungeon_size(target), seed, target), what

        # The same dungeon through a gate.
        if target not in VILLAGE_ROOM:
            other, _ram, _room = boot_to_stage(ROM, addrs, target - 1, "normal", hero)
            o = other.memory
            for i in range(4):
                o[RS + 2 + i] = seed >> 8 * i & 255
            o[RS + 1], o[RS + 11], o[RS + 17] = STAGE_BOSS_ROOM[target - 1], target, 1
            through_gate(other, target)
            quiet(other)
            want = shape(other.memory)
            other.stop(save=False)
            assert got[0] == want[0], f"{what}: { {i: (got[0][i], want[0][i]) for i in SHAPE if got[0][i] != want[0][i]} }"
            bad = [i for i in range(340) if got[1][i] != want[1][i]]
            assert not bad, f"{what}: {len(bad)} tiles of the entrance differ"

        advance_to_sanctuary(pb, addrs, target)
        advance_to_boss(pb, addrs, target)
        assert any(m[EN + i * 28] == 2 and m[EN + i * 28 + 20] & 1 for i in range(32)), f"{what}: no Colossus"
        m[RS + 11] = target + 1
        advance_to_riftwild(pb, addrs, target + 1)
        step = target % 3
        assert m[RS + 46] == target // 3 and not m[RS + 47] & 4 << step, (
            f"{what}: region {m[RS + 46]}, flags {m[RS + 47]:02x}")
        through_gate(pb, target + 1)
        nxt = target + 1
        for _ in range(900):
            go(pb)
            if not m[RS + 17] and m[RS + 1] != STAGE_BOSS_ROOM[target]:
                break
        want = VILLAGE_ROOM[nxt] if nxt in VILLAGE_ROOM else STAGE_START[nxt] + dungeon_entry_cell(
            dungeon_size(nxt), seed, nxt)
        assert m[RS + 1] == want and m[RS + 11] == nxt, f"{what}: the next gate led to room {m[RS + 1]}, not {want}"
        pb.stop(save=False)
    print(f"[warp-after] PASS {len(RUNS)} trips, all five heroes: the gate's own dungeon, its Colossus, the "
          "Riftwild after it and the next gate")


if __name__ == "__main__":
    main()
