#!/usr/bin/env python3
"""#1346: the balance bot treats an armed Aether Lattice decoy as a fixture.

Lifts the bot's own code (rune_layout_from_wram through
puzzle_phase_fixture_at) out of scripts/quintra_balance_bot.lua, runs it
under lupa against a live stage 5 deep-switch row with two decoys, and
checks every armed decoy and every row plate is a fixture while plain floor
is not. Control: without QUINTRA_RUNE_PITCH_ADDR the decoys read as plain
floor, which is what the pilot did before #1346. After a decoy discharges it
is floor again. The launchers must pass the new address.
"""
from __future__ import annotations

import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import test_lattice_glitch as t  # noqa: E402

BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
STAGE, SEED, CELL = 4, 0xEDED18E0, 14


def chunk(start, end):
    a = BOT.index(start)
    return BOT[a:BOT.index(end, a)]


def bot(pb, pitch_addr):
    lua = LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    g.read8 = lambda a: pb.memory[int(a)]
    lua.execute("emu = { read8 = function(_, a) return read8(a) end }")
    lua.execute(chunk("local RUNE_NOTE_IDLE_LO", "-- The visible Waystone layout"))
    lua.execute(chunk("RUNE_N_ADDR = ", "-- The farthest the hero's feet"))
    g.TM, g.PUZZLE_KIND = t.TM, t.KIND
    g.RUNE_N_ADDR, g.RUNE_X_ADDR, g.RUNE_Y_ADDR = t.RUNE_N, t.RUNE_X, t.RUNE_Y
    g.GLITCH_ADDR = t.PHRASE
    g.RUNE_PITCH_ADDR = pitch_addr

    def fixture(x, y):
        # The bot drops these caches every frame.
        lua.execute("rune_layout_cache, puzzle_kind_cache = nil, nil")
        return bool(g.puzzle_phase_fixture_at(x, y))
    return fixture


def main():
    for f in ("scripts/run_balance_bot.sh", "scripts/balance_sweep.py"):
        assert "QUINTRA_RUNE_PITCH_ADDR" in (ROOT / f).read_text(), f
    pb = t.generated_room(STAGE, seed=SEED, local_room=CELL, keep_running=True)
    try:
        assert pb.memory[t.KIND] == t.PUZZLE_PHASE_SWITCH
        got = t.decoys(pb)
        assert len(got) == 2, f"fixture row should carry two decoys: {got}"
        row = t.plates(pb)
        fixture = bot(pb, t.RUNE_PITCH)
        control = bot(pb, 0)
        for _, x, y, _ in got:
            assert fixture(x, y), f"bot would step on decoy ({x},{y})"
            assert not control(x, y), "control: decoys read as floor without the address"
        for x, y in row:
            assert fixture(x, y) and control(x, y)
        floor = [(x, y) for y in range(3, 15) for x in range(2, 18)
                 if pb.memory[t.TM + y * 20 + x] == t.g.BGT_FLOOR]
        assert floor and not any(fixture(x, y) for x, y in floor)
        t.g.clear_hostiles(pb)
        _, x, y, _ = got[0]
        t.feet_on(pb, x, y)
        for _ in range(6):
            pb.tick()
        assert pb.memory[t.TM + y * 20 + x] == t.g.BGT_FLOOR
        assert not fixture(x, y), "a discharged decoy should be floor to the bot"
        assert fixture(*got[1][1:3])
    finally:
        pb.stop(save=False)
    print(f"[bot-lattice] PASS: {len(got)} armed Lattice decoys and 4 plates are "
          f"fixtures, floor is not, a discharged decoy is floor again")


if __name__ == "__main__":
    main()
