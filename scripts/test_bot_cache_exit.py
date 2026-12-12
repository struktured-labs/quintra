#!/usr/bin/env python3
"""#203: the pilot walks out of a Farfold Cache's crystal frame.

Endurance seed 2064128722 (Wolfkin) chased loot inside a cache room's
crystal frame. Its one-tile gaps admit the real body but not the pilot's
2x2-tile route graph, so door_step() saw a 20-cell pocket with no door and
jittered UP/DOWN for 87k frames. This replays door_step() on that exact
tile map and walks the body one pixel per frame with the bot's own
can_step() collision until it reaches the south door.

Run: uv run --with lupa python scripts/test_bot_cache_exit.py
"""
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts" / "quintra_balance_bot.lua").read_text()

# BOTTILES f=3605 room=14, 20x17 compact cache room (21 pillar, 22 crystal,
# 23 rubble, 3 door). Only the south door (row 16, cols 9-10) is open.
CACHE_MAP = "0202020202020202020202020202020202020202/0201010101010101010101010101010101010102/0201010101010101010101010101010101010102/0201010101010101010101010101010101010102/0201010115010101150101011501010115010102/0201010101010116161616160101010101010102/0201010101010101010101010101010101010102/0201010101011601010101010116010101010102/0201010101010101010101010101010101010102/0201010101011601010101010116010101010102/0201010101010101010101010101010101010102/0201010101010116161616160101010117010102/0201010115010101150101011501010115010102/0201010101010101010101010101010101010102/0201010101011701010101010101010101010102/0201010101010101010101010101010101010102/0202020202020202020303020202020202020202"

RS, TM, EN, PL = 0xC000, 0xC200, 0xC400, 0xC800
KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 0x10, 0x20, 0x40, 0x80
MOVE = {KEY_RIGHT: (1, 0), KEY_LEFT: (-1, 0), KEY_UP: (0, -1), KEY_DOWN: (0, 1)}


def load_bot(mem):
    env = {"QUINTRA_RS_ADDR": str(RS), "QUINTRA_TM_ADDR": str(TM),
           "QUINTRA_EN_ADDR": str(EN), "QUINTRA_PL_ADDR": str(PL)}
    lua = LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    g.py_read8 = lambda a: mem[int(a) & 0xFFFF]
    g.py_getenv = lambda k: env.get(k)
    lua.execute("""
        emu = {}
        function emu:read8(a) return py_read8(a) end
        function emu:read16(a) return py_read8(a) + 256 * py_read8(a + 1) end
        function emu:write8() end
        function emu:runFrame() end
        function emu:getKeys() return 0 end
        function emu:setKeys() end
        function emu:currentFrame() return 0 end
        console = {log = function() end}
        os.getenv = function(k) return py_getenv(k) end
    """)
    lua.execute(BOT[:BOT.index("while frames < LIMIT do")])
    return lua


def cache_room():
    mem = bytearray(0x10000)
    for y, row in enumerate(CACHE_MAP.split("/")):
        for x in range(20):
            mem[TM + y * 20 + x] = int(row[2 * x:2 * x + 2], 16)
    # Stage-1 local room 14, inside the cache (secret_pending 2), entered
    # from the north: the only legal threshold is the south door.
    mem[RS + 1], mem[RS + 6], mem[RS + 11], mem[RS + 13] = 14, 0, 0, 2
    return mem


def test_pilot_leaves_the_crystal_frame():
    lua = load_bot(cache_room())
    g = lua.globals()
    px, py = 90, 72  # where the Endurance pilot jittered
    seen = set()
    for frame in range(600):
        if py >= 104:
            print(f"PASS test_pilot_leaves_the_crystal_frame (y={py} after {frame} frames)")
            return
        key = g.door_step(px, py)
        assert key in MOVE, f"no move at {px},{py}: {key}"
        assert g.can_step(px, py, key), f"blocked step {key:#x} at {px},{py}"
        dx, dy = MOVE[key]
        px, py = px + dx, py + dy
        seen.add((px, py))
    raise AssertionError(f"pilot never left the frame: at {px},{py}, {len(seen)} cells")


def main():
    test_pilot_leaves_the_crystal_frame()
    print("[bot-cache-exit] PASS 1 check")


if __name__ == "__main__":
    main()
