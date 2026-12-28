#!/usr/bin/env python3
"""A run with rifts in it can be finished, by every hero (#1926).

One emulator, one run, from stage 3 to the ending. On this seed that is: a rift
ahead from stage 3 to 5; stage 5; the way back from stage 6 to 5; stage 5 again;
a rift ahead from stage 6 to 8; stages 8 and 9; victory.

What is real: every rift (the dial, the Compass, two presses), every dungeon
built by the cart, sanctuary, arena and Colossus of each, the last blow (dealt by
the pilot; the Colossus has one health, the hero cannot die), the walk out into
the Riftwild and its gate, and the ending. What is arranged: the hero is carried
from a dungeon's entrance to its sanctuary, and past the Riftwild's Warden. The
pilot does not play a whole dungeon, with rifts or without.

    uv run --with pyboy --with pillow --with numpy python scripts/test_warp_run.py
"""
import os
import sys

import run_pyboy_checkpoints as pilot
from make_stage_states import (
    advance_to_boss, advance_to_riftwild, advance_to_sanctuary, boot_to_stage, select_rom_topology, symbol_addresses,
)
from quintra_pyboy_env import QuintraPyBoyEnv
from quintra_sram import META_BANK, sram_u16
from quintra_topology import VILLAGE_ROOM
from test_stage_archetypes import EN, PL, ROM, RS, STAGE_START, dungeon_entry_cell, dungeon_size, enter_cell
from test_warp_after import go, quiet, through_gate
from test_warp_back import PAID, WARP, kinds, plans
from test_warp_rift import RIFT, ROOM, SCREEN, page, run, tap
from test_warp_travel import arrive

SEED = "1A2B3C4D"
HEROES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")
ITEM, VICTORY = 3, 12
EXIT = "QUINTRA_KEEP_EXIT_CONFIRM"


def rift(pb, addrs, stage, cell):
    """Walk into the rift's room and go through it."""
    os.environ[EXIT] = "0"
    enter_cell(pb, addrs, stage, int(SEED, 16), cell, 0, None)
    m = pb.memory
    assert m[RIFT], f"stage {stage + 1}, room {cell}: no dial"
    here = ((m[RIFT] - 1) * 8, m[RIFT + 1] * 8)
    os.environ[EXIT] = "1"
    run(pb, 40)
    run(pb, 90, held=here)
    page(pb, "select", held=here)
    run(pb, 6, held=here)
    tap(pb, "a", 10)
    tap(pb, "a", 4)
    os.environ[EXIT] = "0"


def stand_at(m, stage, what):
    want = STAGE_START[stage] + dungeon_entry_cell(dungeon_size(stage), int(SEED, 16), stage)
    assert m[RS + 11] == stage and m[RS + 1] == want, f"{what}: stage {m[RS + 11] + 1}, room {m[RS + 1]}, not {want}"


def colossus(env, addrs, stage, what):
    """Sanctuary, arena, the last blow; the relics that fall."""
    pb, m = env.pb, env.pb.memory
    advance_to_sanctuary(pb, addrs, stage)
    advance_to_boss(pb, addrs, stage)
    boss = next(EN + i * 28 for i in range(32) if m[EN + i * 28] == 2 and m[EN + i * 28 + 20] & 1)
    pilot.reset_pilot()
    obs = env.observe()
    for f in range(0, 30000, 4):
        m[PL + 2], m[PL + 15] = m[PL + 1], 60
        if m[RS + 11] == stage:
            m[boss + 14] = 1
        obs, *_ = env.step(pilot.controller_action(obs, f), 4)
        if m[RS + 11] == stage + 1:
            break
    else:
        raise AssertionError(f"{what}: the Colossus of stage {stage + 1} did not fall")
    env._set_action(0)
    relics = 0
    for _ in range(90):
        go(pb)
        relics = max(relics, kinds(m).count(ITEM))
    return relics


def onward(pb, addrs, stage):
    """Out through the Riftwild, past a village if one lies there, into dungeon `stage`."""
    m = pb.memory
    for _ in range(240):                         # the arena's last beats
        go(pb)
    advance_to_riftwild(pb, addrs, stage)
    through_gate(pb, stage)
    if stage in VILLAGE_ROOM:
        for _ in range(1200):
            go(pb)
            if m[RS + 1] == VILLAGE_ROOM[stage] and m[SCREEN] == ROOM:
                break
        for _ in range(120):
            go(pb)
        m[PL + 9], m[PL + 10], m[PL + 11], m[PL + 12] = 72, 0, 10, 0
        pb.button_press("up")
        for _ in range(400):
            go(pb)
            if m[RS + 1] != VILLAGE_ROOM[stage]:
                break
        pb.button_release("up")
    quiet(pb)


def play(hero):
    who = HEROES[hero]
    plan = plans(SEED)
    first, second = plan[2], plan[5]
    assert first[1] == 4 and second[1] == 7 and second[3] == 4, f"the plan moved: {plan}"
    os.environ[EXIT] = "0"
    addrs = symbol_addresses(ROM)
    start, _ram, _room = boot_to_stage(ROM, addrs, 2, "normal", hero)
    import io
    state = io.BytesIO()
    start.save_state(state)
    start.stop(save=False)
    env = QuintraPyBoyEnv(ROM)
    state.seek(0)
    env.pb.load_state(state)
    pb, m = env.pb, env.pb.memory
    m[RS + WARP] = 0                             # planned for the fixture's own seed
    rift(pb, addrs, 2, first[0])
    os.environ[EXIT] = "1"
    arrive(pb)                                   # the gear page, then stage 5
    os.environ[EXIT] = "0"
    stand_at(m, 4, f"{who}, ahead from 3")
    assert colossus(env, addrs, 4, who) == 1, f"{who}: stage 5's relic"
    onward(pb, addrs, 5)
    stand_at(m, 5, f"{who}, the gate after 5")
    rift(pb, addrs, 5, second[2])                # the way back
    quiet(pb)
    stand_at(m, 4, f"{who}, back from 6")
    assert m[RS + PAID] == 5, f"{who}: paid {m[RS + PAID]}"
    assert colossus(env, addrs, 4, who) == 0, f"{who}: stage 5's relic a second time"
    onward(pb, addrs, 5)
    stand_at(m, 5, f"{who}, the gate after 5 again")
    rift(pb, addrs, 5, second[0])
    os.environ[EXIT] = "1"
    arrive(pb)
    os.environ[EXIT] = "0"
    stand_at(m, 7, f"{who}, ahead from 6")
    assert m[RS + WARP] & 0x1C == 0x1C, f"{who}: marks {m[RS + WARP]:02x}"
    assert colossus(env, addrs, 7, who) == 1, f"{who}: stage 8's relic"
    onward(pb, addrs, 8)
    stand_at(m, 8, f"{who}, the gate after 8")
    colossus(env, addrs, 8, who)
    for _ in range(1500):
        if m[SCREEN] == VICTORY:
            break
        go(pb)
    assert m[SCREEN] == VICTORY, f"{who}: no ending, screen {m[SCREEN]}"
    for _ in range(60):
        pb.tick()
    wins, best = sram_u16(pb, META_BANK, 0xA007), sram_u16(pb, META_BANK, 0xA009)
    assert wins == 1 and best == 0xFFFF, f"{who}: {wins} wins, best time {best}"
    env.close()
    print(f"  {who}: 3 > 5, 6 > 5, 6 > 8, 9, victory; no best time", flush=True)


def main():
    select_rom_topology(ROM)
    for hero in [int(a) for a in sys.argv[1:]] or range(5):
        play(hero)
    print("[warp-run] PASS a run with three rifts in it ends in victory")


if __name__ == "__main__":
    main()
