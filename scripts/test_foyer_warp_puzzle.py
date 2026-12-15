#!/usr/bin/env python3
"""#1156: a Vault Hand foyer warp out of a mid-puzzle Sun Lattice room
leaves the puzzle behind.

The Hand's grab ends in room_apply_foyer_warp, which regenerates the
stage's entry cell in place. It used to skip puzzle_prepare_room_role, so
the foyer kept the room it left: room_puzzle_kind SUN_LATTICE, the lock
set (amber doors, room.c's door palette reads room_combat_sealed ||
room_puzzle_locked), and the old combat seal. While the stale kind lasted,
run_state_record_room_kills skipped the foyer, so the suspend save written
by the warp and every one after it lost the foyer's kills.

The test enters the pinned Golden Temple (stage index 6) Waystone (seed 2064128169, a Sun Lattice;
test_lattice_guards.py uses it too; the slot picker draws late Waystones
from a pool, so the seed is one whose Waystone holds a Sun Lattice) through its real door, checks the
lattice is live and locked, then fires the warp the way the Hand does
(pending_foyer_warp with new_monsters_in_room set) and checks:
  * the foyer's puzzle kind and lock are the foyer's own: equal to what a
    cold CONTINUE of the warp's suspend save builds through the ordinary
    room entry, so the lock no longer holds the doors amber,
  * the foyer's combat seal is its own policy's (the warp refills it, and
    past stage 1 a foyer seals while bodies stand), over a pack to clear,
  * the warp wrote a whole suspend record naming the foyer, and the
    run_state it saved matches the live one,
With the foyer's own kind (none), run_state_record_room_kills stamps
foyer kills again; the kind check covers that.
"""
import io
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pyboy import PyBoy  # noqa: E402
from quintra_sram import sram_bank, suspend_complete  # noqa: E402
from quintra_topology import (STAGE_START, dungeon_entry_cell,  # noqa: E402
                              dungeon_size, mission_graph)
from test_stage_archetypes import generated_room  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc")).resolve()
STAGE, SEED = 6, 2064128169      # stage index 6: the Golden Temple
PUZZLE_NONE, PUZZLE_SUN_LATTICE = 0, 5
TITLE, ROOM = 1, 5
ENT_ENEMY, EF_ACTIVE, ENTITY_SIZE = 2, 0x01, 28
RS_ROOM_COUNTER = 1               # run_state_t.room_counter
SAVE_HDR = 5                      # "QS", version, run/player lengths
FAIL = []


SYMBOLS = ("_run_state", "_player", "_entities", "_loop_current_screen",
           "_room_puzzle_kind", "_room_puzzle_locked", "_room_combat_sealed",
           "_new_monsters_in_room", "_pending_foyer_warp")


def symbol_addresses(rom):
    text = rom.with_suffix(".noi").read_text()
    out = {}
    for name in SYMBOLS:
        match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", text)
        if not match:
            raise RuntimeError(f"missing ROM symbol {name}")
        out[name] = int(match.group(1), 16) & 0xFFFF
    match = re.search(r"DEF _room_tick 0x([0-9A-Fa-f]+)", text)
    if not match:
        raise RuntimeError("missing ROM symbol _room_tick")
    full = int(match.group(1), 16)
    out["room_tick"] = (full >> 16, full & 0xFFFF)
    return out


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def until(pb, pred, limit):
    for _ in range(limit):
        if pred():
            return True
        pb.tick()
    return pred()


def puzzle_state(pb, a):
    m = pb.memory
    return (m[a["_room_puzzle_kind"]], m[a["_room_puzzle_locked"]],
            m[a["_room_combat_sealed"]])


def enemies(pb, a):
    m = pb.memory
    return [i for i in range(32)
            if m[a["_entities"] + i * ENTITY_SIZE] == ENT_ENEMY
            and m[a["_entities"] + i * ENTITY_SIZE + 1] & EF_ACTIVE]


def run_state_bytes(pb, a, n):
    return bytes(pb.memory[a["_run_state"] + i] for i in range(n))


def continue_state(save, a):
    """Cold boot the battery, CONTINUE, and read the room's puzzle state."""
    scr = a["_loop_current_screen"]
    pb = PyBoy(str(ROM), window="null", sound_emulated=False, cgb=True,
               ram_file=io.BytesIO(save + bytes(len(save) * 3)))
    try:
        if not until(pb, lambda: pb.memory[scr] == TITLE, 2400):
            return None, None
        pb.tick(90)
        pb.button_press("a")
        pb.tick(3)
        pb.button_release("a")
        if not until(pb, lambda: pb.memory[scr] == ROOM, 900):
            return None, None
        pb.tick(30)
        return puzzle_state(pb, a), pb.memory[a["_run_state"] + RS_ROOM_COUNTER]
    finally:
        pb.stop(save=False)


def main():
    a = symbol_addresses(ROM)
    graph = mission_graph(dungeon_size(STAGE), SEED, STAGE)
    waystone = graph["waystone"]
    foyer = STAGE_START[STAGE] + dungeon_entry_cell(dungeon_size(STAGE), SEED, STAGE)
    pb = generated_room(STAGE, SEED, local_room=waystone, keep_running=True)
    try:
        m = pb.memory
        kind, locked, _sealed = puzzle_state(pb, a)
        check(kind == PUZZLE_SUN_LATTICE and locked == 1,
              f"the stage-7 Waystone is a locked Sun Lattice (kind {kind}, locked {locked})")
        check(m[a["_run_state"] + RS_ROOM_COUNTER] != foyer,
              "the Waystone is not the foyer")

        # The Vault Hand's grab: vault_hand_tick sets pending_foyer_warp while
        # the Hand keeps new_monsters_in_room up, and the next room_tick
        # applies the warp. This room has no Hand, and new_monsters_draw
        # drops new_monsters_in_room each frame, so raise both at room_tick's
        # entry, once.
        armed = []

        def grab(_ctx):
            if not armed:
                m[a["_new_monsters_in_room"]] = 1
                m[a["_pending_foyer_warp"]] = 1
                armed.append(1)

        bank, at = a["room_tick"]
        pb.hook_register(bank, at, grab, None)
        check(until(pb, lambda: m[a["_pending_foyer_warp"]] == 0, 30),
              "room_tick applied the foyer warp")
        check(until(pb, lambda: m[a["_run_state"] + RS_ROOM_COUNTER] == foyer, 30),
              f"the warp lands in the foyer (room {foyer})")
        def foyer_saved():
            data = sram_bank(pb, 0)
            return suspend_complete(data) and data[SAVE_HDR + RS_ROOM_COUNTER] == foyer

        check(until(pb, foyer_saved, 120),
              "the warp wrote a whole suspend record naming the foyer")
        save = sram_bank(pb, 0)
        n_rs = save[3]
        # The save is the warp's last step (room_apply_foyer_warp); the
        # regeneration before it spans about 24 frames.
        warped = puzzle_state(pb, a)
        kind, locked, sealed = warped
        check(kind != PUZZLE_SUN_LATTICE,
              f"the foyer drops the Waystone's Sun Lattice (kind {kind})")
        check(not locked, f"the foyer's doors are not puzzle-locked (locked {locked})")
        # The warp refills the foyer (room_respawn_bypass), and past stage 1
        # the foyer's own policy seals it while bodies stand
        # (puzzle_combat_seal_policy). A seal is only right with something
        # to clear: a sealed, empty foyer would hold the hero for good.
        bodies = len(enemies(pb, a))
        check(sealed == 1 and bodies > 0,
              f"the foyer's own combat seal holds over its refilled pack "
              f"(sealed {sealed}, {bodies} bodies)")

        check(bytes(save[SAVE_HDR:SAVE_HDR + n_rs]) == run_state_bytes(pb, a, n_rs),
              "the saved run_state matches the live one")
    finally:
        pb.stop(save=False)

    resumed, room = continue_state(save, a)
    check(resumed is not None and room == foyer,
          f"CONTINUE of the warp's save resumes in the foyer (room {room})")
    if resumed is not None:
        check(warped[:2] == resumed[:2],
              f"warp puzzle state {warped[:2]} == the foyer's own on CONTINUE {resumed[:2]}")

    print(f"[foyer-warp-puzzle] {'PASS' if not FAIL else 'FAIL ' + str(len(FAIL))}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
