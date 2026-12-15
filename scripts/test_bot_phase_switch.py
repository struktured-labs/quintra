#!/usr/bin/env python3
"""The balance bot's phase-switch policy solves the real row (#608).

The phase switch is rune_row.c's call-and-response row: the room flashes a
3-5 note phrase on four plates, then the hero walks the plates in that order.
The balance bot used to run a solver for a retired XOR panel lattice there.

This test lifts the bot's own Lua (phase_switch_step and its helpers) out of
scripts/quintra_balance_bot.lua, runs it under lupa against a live PyBoy
room, and feeds its keys to the joypad. Only routing is stubbed: a walker
that follows the clear road on row 8 between the plates stands in for the
bot's whole-field body router.

The room is entered after its entry echo has finished, so the policy has to
provoke a replay with a wrong press, listen to it, and play it back. With
the policy's listener disabled the room is never solved (control).
"""
from __future__ import annotations

import io
import re
import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_puzzles as tp  # noqa: E402
from quintra_topology import dungeon_size, mission_graph  # noqa: E402

BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
PHASE_BIT = 1 << 2   # the deep switch (test_puzzles.deep_phase_contract)
BUTTONS = ((0x10, "right"), (0x20, "left"), (0x40, "up"), (0x80, "down"))


def lua_chunk(start: str, end: str) -> str:
    a = BOT.index(start)
    return BOT[a:BOT.index(end, a)]


def bot_lua(pb, flash_tile=None):
    """The bot's phase-switch functions, bound to this PyBoy.

    flash_tile replaces the flash tile id the listener watches for; the
    control passes one no plate ever shows.
    """
    lua = LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    g.TM = tp.TM
    g.PUZZLE_KIND = tp.KIND
    g.read8 = lambda a: pb.memory[int(a)]
    g.DEBUG = False
    lua.execute("""
        emu = { read8 = function(_, a) return read8(a) end }
        KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 0x10, 0x20, 0x40, 0x80
        function debug_log(_) end
        -- Stand-in router: get the feet onto road row 8, slide along it,
        -- then step onto the plate row. Row 8 holds no plate.
        function body_goal_step(px, py, gx, gy)
            local fx, fy = math.floor((px + 8) / 8), math.floor((py + 12) / 8)
            local tx, ty = math.floor((gx + 8) / 8), math.floor((gy + 12) / 8)
            if fx ~= tx then
                if fy ~= 8 then return fy < 8 and KEY_DOWN or KEY_UP end
                return fx < tx and KEY_RIGHT or KEY_LEFT
            end
            if fy ~= ty then return fy < ty and KEY_DOWN or KEY_UP end
            return 0
        end
    """)
    lua.execute(lua_chunk("local RUNE_NOTE_IDLE_LO", "-- The visible Waystone layout"))
    # The live plate positions: the row is mirrored per seed (deep-puzzles
    # PR), and the launchers pass these addresses to the real bot too.
    lua.execute(lua_chunk("RUNE_N_ADDR = ", "function puzzle_rune_layout()"))
    g.RUNE_N_ADDR = tp.addr("_room_rune_count")
    g.RUNE_X_ADDR = tp.addr("_room_rune_x")
    g.RUNE_Y_ADDR = tp.addr("_room_rune_y")
    lua.execute(lua_chunk("PHASE_PLATE_X, PHASE_PLATE_Y", "function exact_body_goal_step"))
    chunk = lua_chunk("local PHASE_NOTE_GAP", "-- Solve every authored non-combat room")
    if flash_tile is not None:
        chunk, n = re.subn(r"local PHASE_FLASH_TILE = \d+",
                           f"local PHASE_FLASH_TILE = {flash_tile}", chunk)
        assert n == 1
    lua.execute(chunk)
    # The room-entry reset from puzzle_controller_step.
    lua.execute("""
        function phase_reset(frame)
            phase_phrase, phase_flash, phase_last_note = {}, 0, frame
            phase_playing, phase_progress, phase_feet = false, 0, 0
            phase_provoke, phase_arrive_frame = 1, -1000
        end
    """)
    return g


def press(pb, keys, held):
    for bit, name in BUTTONS:
        want = bool(keys & bit)
        if want and name not in held:
            pb.button_press(name)
            held.add(name)
        elif not want and name in held:
            pb.button_release(name)
            held.discard(name)


def read_i16(pb, a):
    v = pb.memory[a] | (pb.memory[a + 1] << 8)
    return v - 0x10000 if v & 0x8000 else v


def drive(pb, g, label, budget=2400):
    """Run the bot's policy until the row is lit; return frames used."""
    held = set()
    g.phase_reset(0)
    xs, ys = tp.addr("_room_rune_x"), tp.addr("_room_rune_y")
    plates = tuple((pb.memory[xs + i], pb.memory[ys + i]) for i in range(4))
    for frame in range(budget):
        tp.clear_hostiles(pb)
        px, py = read_i16(pb, tp.PL + 9), read_i16(pb, tp.PL + 11)
        keys = g.phase_switch_step(1, px, py, frame)
        if keys is None:
            press(pb, 0, held)
            lit = [pb.memory[tp.TM + y * 20 + x] for x, y in plates]
            assert all(tp.BGT_NOTE_LIT_0 <= t <= tp.BGT_NOTE_LIT_0 + 3 for t in lit), (
                f"{label}: policy stopped with the row unlit: {lit}")
            assert pb.memory[tp.RS + 28] & PHASE_BIT, (
                f"{label}: row lit but the phase bit is clear")
            return frame
        press(pb, int(keys), held)
        pb.tick()
    phrase_len = pb.memory[tp.addr("_room_row_len")]
    phrase = [pb.memory[tp.addr("_room_row_phrase") + i] for i in range(phrase_len)]
    heard = [g.phase_phrase[i + 1] - 1 for i in range(len(g.phase_phrase))]
    raise AssertionError(
        f"{label}: not solved in {budget} frames; phrase={phrase} heard={heard} "
        f"playing={g.phase_playing} progress={g.phase_progress}")


def main():
    seed = 0xDEED1200
    graph = mission_graph(dungeon_size(0), seed, 0)
    results = {}

    def probe(pb, _tiles):
        assert pb.memory[tp.KIND] == 3, "not a phase-switch room"
        assert not (pb.memory[tp.RS + 28] & PHASE_BIT)
        buf = io.BytesIO()
        pb.save_state(buf)
        g = bot_lua(pb)
        results["frames"] = drive(pb, g, "entered after the echo")
        # Control from the same room state: ignore every flash.
        buf.seek(0)
        pb.load_state(buf)
        deaf = bot_lua(pb, flash_tile=0)
        try:
            drive(pb, deaf, "control", budget=1500)
        except AssertionError as e:
            results["control"] = str(e).split(";")[0]
        else:
            raise AssertionError("control solved the row without hearing the echo")

    tp.generated_room(0, seed, local_room=graph["deep_switch"], probe=probe)
    assert "frames" in results and "control" in results, results
    print(f"[bot-phase-switch] solved the stage 1 row after a provoked replay "
          f"in {results['frames']} frames; deaf control failed as expected")


if __name__ == "__main__":
    main()
