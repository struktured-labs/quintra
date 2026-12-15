#!/usr/bin/env python3
"""#1299: the balance bot never routes its feet over a corrupted decoy plate.

Lifts the bot's own rune-fixture code (rune_layout_from_wram,
puzzle_rune_layout, puzzle_rune_fixture_at) out of
scripts/quintra_balance_bot.lua, runs it under lupa against a live stage 5
Rune Sequence court with two decoys, and checks every armed decoy and every
plate is a fixture while plain floor is not. Control: without the decoy
address (QUINTRA_GLITCH_ADDR unset) the decoys read as plain floor, which is
what the pilot did before #1299. After a decoy discharges it is floor again.
"""
from __future__ import annotations

import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import test_glitch_tiles as t  # noqa: E402

BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
STAGE, SEED, CELL = 4, 0x1299ABCD, 1


def chunk(start, end):
    a = BOT.index(start)
    return BOT[a:BOT.index(end, a)]


def bot(pb, glitch_addr):
    lua = LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    g.read8 = lambda a: pb.memory[int(a)]
    lua.execute("emu = { read8 = function(_, a) return read8(a) end }")
    lua.execute(chunk("local RUNE_NOTE_IDLE_LO", "-- The visible Waystone layout"))
    lua.execute(chunk("RUNE_N_ADDR = ", "-- The phase switch's call-and-response row"))
    g.TM, g.PUZZLE_KIND = t.TM, t.KIND
    g.RUNE_N_ADDR, g.RUNE_X_ADDR, g.RUNE_Y_ADDR = t.RUNE_N, t.RUNE_X, t.RUNE_Y
    g.GLITCH_ADDR = glitch_addr

    def fixture(x, y):
        # The bot drops these caches every frame.
        lua.execute("rune_layout_cache, puzzle_kind_cache = nil, nil")
        return bool(g.puzzle_rune_fixture_at(x, y))
    return fixture


def main():
    assert "QUINTRA_GLITCH_ADDR" in (ROOT / "scripts/run_balance_bot.sh").read_text()
    assert "QUINTRA_GLITCH_ADDR" in (ROOT / "scripts/balance_sweep.py").read_text()
    pb = t.generated_room(STAGE, seed=SEED, local_room=CELL, keep_running=True)
    try:
        got = t.decoys(pb)
        assert len(got) == 2, f"fixture room should carry two decoys: {got}"
        plates = [(pb.memory[t.RUNE_X + i], pb.memory[t.RUNE_Y + i])
                  for i in range(pb.memory[t.RUNE_N])]
        fixture = bot(pb, t.PHRASE)
        control = bot(pb, 0)
        for _, x, y in got:
            assert fixture(x, y), f"bot would step on decoy ({x},{y})"
            assert not control(x, y), "control: decoys read as floor without the address"
        for x, y in plates:
            assert fixture(x, y) and control(x, y)
        floor = [(x, y) for y in range(3, 15) for x in range(2, 18)
                 if pb.memory[t.TM + y * 20 + x] == t.BGT_FLOOR]
        assert floor and not any(fixture(x, y) for x, y in floor)
        # Discharge the first decoy: it is plain floor to the bot again.
        t.clear_hostiles(pb)
        _, x, y = got[0]
        t.put16(pb, t.PL + 9, x * 8 - 8)
        t.put16(pb, t.PL + 11, y * 8 - 12)
        for _ in range(6):
            pb.tick()
        assert pb.memory[t.TM + y * 20 + x] == t.BGT_FLOOR
        assert not fixture(x, y), "a discharged decoy should be floor to the bot"
        assert fixture(*got[1][1:])
    finally:
        pb.stop(save=False)
    print("[bot-glitch] PASS: the pilot treats armed decoys as fixtures and "
          "discharged ones as floor (control: blind without the address)")


if __name__ == "__main__":
    main()
