#!/usr/bin/env python3
"""#1088: the Lua balance bot keeps its stand-off from Bombers.

In the Ember Depths entry room (55) the bot's approach-and-fire loop walked
the ranged kits into Bombers: 20 of 30 Normal holds died there, 108 of 129
contact hits with the hero closing faster than the slow Walker.
reaper_body_away() now holds Bombers (kind 6) at BOMBER_BODY_MARGIN, as it
holds the Stage Reaper (#203). This replays it on an open room with the
bot's own can_step() collision:

  * a hero inside the margin gets a key, and walking it reaches the margin;
  * a hero already clear gets nil (no stand-off beyond the margin);
  * an Orc (kind 4) inside the margin is left alone (unchanged behaviour),
    while the Reaper (kind 34) keeps its stand-off;
  * QUINTRA_BOT_BOMBER_MARGIN=0 turns the Bomber stand-off off.

Run: uv run --with lupa python scripts/test_bot_bomber_standoff.py
"""
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts" / "quintra_balance_bot.lua").read_text()

RS, TM, EN, PL = 0xC000, 0xC200, 0xC400, 0xC800
BOMBER, ORC, REAPER = 6, 4, 34


def load_bot(mem, extra_env=None):
    env = {"QUINTRA_RS_ADDR": str(RS), "QUINTRA_TM_ADDR": str(TM),
           "QUINTRA_EN_ADDR": str(EN), "QUINTRA_PL_ADDR": str(PL)}
    env.update(extra_env or {})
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


def open_room(kind, bx=80, by=64):
    mem = bytearray(0x10000)
    for y in range(17):
        for x in range(20):
            wall = x in (0, 19) or y in (0, 16)
            mem[TM + y * 20 + x] = 2 if wall else 1
    mem[RS + 1], mem[RS + 6], mem[RS + 11], mem[RS + 13] = 14, 0, 0, 0
    e = EN + 3 * 28                       # slot 3: an active enemy
    mem[e], mem[e + 1], mem[e + 17] = 2, 1, kind
    mem[e + 3], mem[e + 7], mem[e + 25] = bx, by, 0xDD
    return mem


def separation(px, py, bx=80, by=64, w=13, h=13):
    """Gap between the hero hurtbox (x+5..x+11, y+9..y+15) and the body."""
    return max(bx - (px + 11), (px + 5) - (bx + w), by - (py + 15), (py + 9) - (by + h))


def main() -> int:
    bad = []
    g = load_bot(open_room(BOMBER)).globals()
    margin = g.BOMBER_BODY_MARGIN or 4  # main before #1088 has no Bomber margin
    move = {0x10: (1, 0), 0x20: (-1, 0), 0x40: (0, -1), 0x80: (0, 1)}  # bot's KEY_*
    # Hero just left of the Bomber, 3 px clear: inside the margin.
    px, py = 66, 58
    start = separation(px, py)
    for step in range(40):
        key = g.reaper_body_away(px, py)
        if key is None:
            break
        if key not in move or not g.can_step(px, py, key):
            bad.append(f"bad stand-off step {key} at {px},{py}")
            break
        px, py = px + move[key][0], py + move[key][1]
    end = separation(px, py)
    print(f"[bot-bomber] from gap {start} px the bot stepped to gap {end} px (margin {margin})")
    if not (start < margin <= end):
        bad.append(f"stand-off ended at gap {end}, want >= {margin} from {start}")
    if g.reaper_body_away(40, 58) is not None:
        bad.append("a hero far from the Bomber was moved")
    g_orc = load_bot(open_room(ORC)).globals()
    if g_orc.reaper_body_away(66, 58) is not None:
        bad.append("an Orc inside the margin moved the hero (behaviour change)")
    g_rp = load_bot(open_room(REAPER)).globals()
    if g_rp.reaper_body_away(66, 58) is None:
        bad.append("the Reaper lost its stand-off")
    g_off = load_bot(open_room(BOMBER), {"QUINTRA_BOT_BOMBER_MARGIN": "0"}).globals()
    if g_off.reaper_body_away(66, 58) is not None:
        bad.append("QUINTRA_BOT_BOMBER_MARGIN=0 did not turn the stand-off off")
    if bad:
        print(f"[bot-bomber] FAIL {bad}")
        return 1
    print("[bot-bomber] PASS Bombers keep the body stand-off; Orcs unchanged, Reaper kept")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
