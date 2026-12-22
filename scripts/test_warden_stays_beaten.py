#!/usr/bin/env python3
"""#1516: a beaten Warden stays beaten for the rest of the run.

Each case enters a seed's Warden (or deep Warden) cell through a real maze
door, kills the Warden with the hero's own shots so combat.c sets the cell's
beaten bit, then crosses the same door again. The cell must come back empty:
no Sentinel, Bellwarden, late Warden or escort. Before the fix the main
mini-boss spawn in procgen.c ignored the bit and rebuilt the whole encounter
at full HP on every re-entry.

A control crosses in a second time with the bit cleared: the Warden is back,
which is what makes the empty re-entry mean something (the cell is kept out
of the ordinary respawn cooldown, so it repopulates unless the bit holds it).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_topology import dungeon_size, mission_graph
from make_stage_states import symbol_addresses
from test_stage_archetypes import EN, PL, ROM, RS, enter_cell, generated_room, put16

SEED = 0xCAFE1234
ENT_ENEMY = 2
ENEMY_STONE_SENTINEL, ENEMY_DREAD_BELL = 1, 20
ENEMY_AUX_BELLWARDEN = 0xB1
WARDEN_BIT = 1 << 3          # run_state.h RUN_WARDEN_BOON_BIT  (dungeon_puzzles)
DEEP_BIT = 1 << 7            # run_state.h RUN_DEEP_WARDEN_BIT  (dungeon_phase)
PUZZLES, PHASE = RS + 27, RS + 28
SECRET = RS + 13              # run_state.secret_pending: 2 = inside a vault


def enemies(pb):
    return [EN + i * 28 for i in range(32)
            if pb.memory[EN + i * 28] == ENT_ENEMY and pb.memory[EN + i * 28 + 1] & 1]


def wardens(pb):
    return [e for e in enemies(pb)
            if pb.memory[e + 17] == ENEMY_STONE_SENTINEL
            or (pb.memory[e + 17] == ENEMY_DREAD_BELL
                and pb.memory[e + 19] == ENEMY_AUX_BELLWARDEN)]


def g16(pb, a):
    return pb.memory[a] | pb.memory[a + 1] << 8


def kill_warden(pb, label):
    """The hero's real shots (as test_late_minibosses' kill_for_reward):
    the escorts are cleared, the Warden is set beside the hero, A fires."""
    for e in enemies(pb):
        if e not in wardens(pb):
            pb.memory[e] = pb.memory[e + 1] = 0
    for _ in range(40):
        w = wardens(pb)
        if not w:
            return
        e = w[0]
        pb.memory[e + 14] = 1
        pb.memory[PL + 15] = 120             # i-frames: the hero is not the subject
        pb.memory[PL + 2] = pb.memory[PL + 1]
        side = "left" if g16(pb, PL + 9) >= 96 else "right"
        put16(pb, e + 3, g16(pb, PL + 9) + (-32 if side == "left" else 32))
        put16(pb, e + 7, g16(pb, PL + 11))
        pb.button(side)
        pb.tick(2)
        pb.button("a")
        pb.tick(10)
    raise AssertionError(f"{label}: the hero's shots did not kill the Warden")


def case(stage, role, control=False):
    label = f"stage {stage} {role}" + (" (control)" if control else "")
    local = mission_graph(dungeon_size(stage), SEED, stage)[role]
    bit_addr, bit = (PHASE, DEEP_BIT) if role == "deep_warden" else (PUZZLES, WARDEN_BIT)
    pb = generated_room(stage, SEED, local_room=local, keep_running=True)
    try:
        pb.tick(30)
        assert wardens(pb), f"{label}: no Warden on the first visit {[pb.memory[e + 17] for e in enemies(pb)]}"
        assert not pb.memory[bit_addr] & bit, f"{label}: beaten bit set before the kill"
        kill_warden(pb, label)
        pb.tick(30)
        assert pb.memory[bit_addr] & bit, f"{label}: the kill did not set the cell's beaten bit"
        if control:
            pb.memory[bit_addr] &= ~bit & 0xFF
        puzzles = pb.memory[PUZZLES]
        phase = pb.memory[PHASE]

        def keep(pb2, _):
            pb2.memory[PUZZLES] = puzzles   # enter_cell rewrites the seed-first state
        enter_cell(pb, symbol_addresses(ROM), stage, SEED, local,
                   dungeon_phase=phase, pre_cross=keep)
        pb.tick(30)
        back = [(pb.memory[e + 17], hex(pb.memory[e + 19])) for e in enemies(pb)]
        if control:
            assert wardens(pb), f"{label}: the Warden did not come back with its bit clear {back}"
            return f"{label}: back ({len(back)} enemies)"
        assert pb.memory[bit_addr] & bit, f"{label}: re-entry lost the beaten bit"
        assert not back, f"{label}: re-entry rebuilt the encounter {back}"
        return f"{label}: empty"
    finally:
        pb.stop(save=False)


def vault_case(stage, role):
    """The clear-room net must not mark the Warden beaten from inside a
    secret vault: the vault keeps its parent's cell and has no hostiles."""
    label = f"stage {stage} {role} vault"
    local = mission_graph(dungeon_size(stage), SEED, stage)[role]
    bit_addr, bit = (PHASE, DEEP_BIT) if role == "deep_warden" else (PUZZLES, WARDEN_BIT)
    pb = generated_room(stage, SEED, local_room=local, keep_running=True)
    try:
        pb.tick(30)
        assert wardens(pb), f"{label}: no Warden on the first visit"
        pb.memory[SECRET] = 2                # inside the parent cell's vault
        for e in enemies(pb):
            pb.memory[e] = pb.memory[e + 1] = 0
        for _ in range(60):
            pb.memory[PL + 15] = 120
            pb.memory[SECRET] = 2
            pb.tick()
        assert not pb.memory[bit_addr] & bit, f"{label}: an empty vault marked the Warden beaten"
        return f"{label}: not beaten"
    finally:
        pb.stop(save=False)


def main():
    out = []
    for stage, role in ((0, "warden"), (4, "deep_warden"), (5, "warden"),
                        (6, "warden"), (8, "deep_warden")):
        out.append(case(stage, role))
    out.append(case(0, "warden", control=True))
    out.append(vault_case(0, "warden"))
    out.append(vault_case(4, "deep_warden"))
    print("[warden-stays-beaten] PASS " + "; ".join(out))


if __name__ == "__main__":
    main()
