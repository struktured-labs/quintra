#!/usr/bin/env python3
"""#1546: the balance bot gives up on a drop its route never reaches.

vespine-rope (Vespine, Easy, world 2064128343) stalled in cleared room 16
for the rest of the run in 9 of 36 holds on #1536's ROM. The hero stood at
(55,11) under the north wall; a coin lay at (75,11). target_step plans in
8px body cells from the drop's cell, (ey + 4) / 8 = row 1, which no body
cell can occupy (it would overlap the wall row), so target_step asked UP
every frame; the hero had entered by that north door, and the arrival-lip
guard turns an UP inside 12 px of the top into DOWN. The two answered each
other for 20,000 frames, though the cart's pickup box was five pixels away.

This replays the bot's own pickup_target, target_step, can_step and
loot_pursuit_stale on room 16's tile map (BOTTILES, #1536 hold 2), walking
the body one pixel per pressed direction:
  1. control: with the give-up disabled the route never touches the coin
     in 3,000 frames (the stall reproduces);
  2. with it, the coin is dropped within LOOT_GIVE_UP_FRAMES (+ the gap)
     and pickup_target then returns nothing, so the room's exit routing
     takes over;
  3. a coin the route does reach is collected and never given up;
  4. an interrupted pursuit (combat in between) starts its clock over;
  5. a pursuit that keeps closing in, however slowly, is never given up;
  6. a Riftwell is judged the same way: a hurt hero turned back from it by a
     body beside it gives it up and goes on (#1892's CI: 10,000 frames of
     pacing), while a well he can reach, or one in another room, still draws him.

Run: uv run --with lupa python scripts/test_bot_loot_give_up.py
"""
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts" / "quintra_balance_bot.lua").read_text()

# BOTTILES room=16 (stage 1, 20x17, camera 0,0): 21 pillar, 22 crystal,
# 23 rubble, 3 doors (north cols 9-10, west rows 8-9).
ROOM16 = ("0202020202020202020303020202020202020202/0201010115150101010101010101010101010101/"
          "0201010115151701010101010101010101010101/0201010116150101010101010116010101010101/"
          "0201010117010101010101010101011501010101/0201010101011601010101010101011601010101/"
          "0201010101010101010101010101010101010101/0201010101010101010101010101010101010101/"
          "0301010101010101010101010101010101010101/0301010101010101010101010101010101010101/"
          "0201010101010101010101010101010101010101/0201010101010101010101010101010101010101/"
          "0201010101011601010101010101011601010101/0201010101160101010101010101160101010101/"
          "0201010101010101010101010101160101010101/0201010101010101010101010101010101151515/"
          "0201010101010101010101010101010101010115")

RS, TM, EN, PL = 0xC000, 0xC200, 0xC400, 0xC800
KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 0x10, 0x20, 0x40, 0x80
MOVE = {KEY_RIGHT: (1, 0), KEY_LEFT: (-1, 0), KEY_UP: (0, -1), KEY_DOWN: (0, 1)}
SLOT = 5

failures = []


def check(ok: bool, label: str) -> None:
    print(("PASS " if ok else "FAIL ") + label)
    if not ok:
        failures.append(label)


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


def room16(coin=(75, 11)):
    mem = bytearray(0x10000)
    for y, row in enumerate(ROOM16.split("/")):
        for x in range(20):
            mem[TM + y * 20 + x] = int(row[2 * x:2 * x + 2], 16)
    mem[RS + 1] = 16
    mem[RS + 6] = 2         # entered by the north door (the arrival lip)
    p = EN + SLOT * 28
    mem[p], mem[p + 1], mem[p + 17] = 3, 1, 1     # a live coin
    mem[p + 3], mem[p + 7] = coin
    return mem


def touches(px, py, ex, ey):
    """pickup_note_overlap's (and the cart's) body-on-pickup box."""
    return px + 16 > ex and ex + 6 > px and py + 16 > ey and ey + 6 > py


def walk(lua, mem, px, py, frames, give_up=True, pause=None):
    """The loot branch of the main loop, one frame at a time. Returns
    (outcome, frame, pos): 'touched', 'dropped' or 'stalled'."""
    g = lua.globals()
    for f in range(frames):
        if pause and pause[0] <= f < pause[1]:
            continue        # combat elsewhere: the loot branch does not run
        loot = g.pickup_target(px, py, 10, 10, 0)
        if loot is None:
            return "dropped", f, (px, py)
        if touches(px, py, loot.x, loot.y):
            return "touched", f, (px, py)
        dx, dy = loot.x - px, loot.y - py
        direct = (KEY_RIGHT if dx > 0 else KEY_LEFT) if abs(dx) > abs(dy) \
            else (KEY_DOWN if dy > 0 else KEY_UP)
        keys = int(g.target_step(px, py, loot.x, loot.y, direct, 0) or 0)
        # The main loop's arrival-lip guard: entered by the north door
        # (RS + 6 == 2), an UP inside 12 px of the top becomes DOWN, so a
        # recovery nudge cannot cross back. It answers every UP the route
        # asks for to reach row 1.
        if py < 12 and keys & KEY_UP:
            keys = (keys % 16) + KEY_DOWN
        if give_up:
            g.loot_pursuit_stale(loot, px, py, f)
        for bit, (mx, my) in MOVE.items():
            if keys & bit and g.can_step(px, py, bit):
                px, py = px + mx, py + my
    return "stalled", frames, (px, py)


# 1. Control: the stall, without the give-up.
mem = room16()
out, f, pos = walk(load_bot(mem), mem, 55, 11, 3000, give_up=False)
check(out == "stalled", f"control: the route never touches the coin ({out} at f{f}, {pos})")

# 2. With it: dropped within the budget, and nothing is chosen after.
mem = room16()
lua = load_bot(mem)
budget = int(lua.globals().LOOT_GIVE_UP_FRAMES)
gap = int(lua.globals().LOOT_PURSUIT_GAP)
out, f, pos = walk(lua, mem, 55, 11, 3000)
check(out == "dropped" and f <= budget + gap + 2,
      f"the unreachable coin is dropped within {budget} frames ({out} at f{f}, {pos})")
check(lua.globals().pickup_target(*pos, 10, 10, 0) is None,
      "after the give-up pickup_target leaves the coin for the rest of the room")

# 3. A reachable coin in the open (row 7) is walked to and touched.
mem = room16(coin=(120, 60))
out, f, pos = walk(load_bot(mem), mem, 55, 60, 3000)
check(out == "touched", f"a reachable coin is collected, not given up ({out} at f{f})")

# 4. An interrupted pursuit starts over: combat from frame 300 to 500 means
# the 600-frame clock restarts at 500, so nothing is dropped before 1100.
mem = room16()
out, f, pos = walk(load_bot(mem), mem, 55, 11, 3000, pause=(300, 500))
check(out == "dropped" and f >= 500 + budget,
      f"a pursuit interrupted by combat starts its clock over ({out} at f{f})")

# 5. Slow but real progress is never given up: the hero closes one pixel
# every ten frames for 1,200 frames (a long detour that keeps gaining).
mem = room16(coin=(150, 60))
lua = load_bot(mem)
g = lua.globals()
loot = g.pickup_target(20, 60, 10, 10, 0)
gave_up = loot is None or any(
    g.loot_pursuit_stale(loot, 20 + f // 10, 60, f) for f in range(1200))
check(not gave_up and g.pickup_target(140, 60, 10, 10, 0) is not None,
      "a pursuit that keeps closing in is never given up")

# 6. The Riftwell at (40,48), as in hold 63: the flee step holds the hero
# between 107 and 109 px, so the distance stops falling.
mem = room16()
p = EN + SLOT * 28
mem[p + 3], mem[p + 7], mem[p + 17] = 40, 48, 16
lua = load_bot(mem)
g = lua.globals()
check(g.riftwell_target(108, 60, 16, 16, 4, 4) is None, "a hero at full health ignores the well")
gone = None
for f in range(3000):
    px = 107 + f % 3
    well = g.riftwell_target(px, 60, 15, 16, 4, 4)
    if well is None:
        gone = f
        break
    g.loot_pursuit_stale(well, px, 60, f)
check(gone is not None and gone <= budget + gap + 2,
      f"a well he is turned back from is given up within {budget} frames (f{gone})")
mem[RS + 1] = 17
check(g.riftwell_target(108, 60, 15, 16, 4, 4) is not None, "a well in the next room draws him again")
mem = room16()
mem[p + 3], mem[p + 7], mem[p + 17] = 40, 48, 16
lua = load_bot(mem)
g = lua.globals()
kept = True
for f in range(1300):               # a pixel every 20 frames: slow, but closing in
    well = g.riftwell_target(108 - f // 20, 60, 15, 16, 4, 4)
    kept = kept and well is not None
    if well is not None:
        g.loot_pursuit_stale(well, 108 - f // 20, 60, f)
check(kept, "a well he keeps closing in on is never given up")

print(f"[bot-loot-give-up] {'FAIL' if failures else 'PASS'} "
      f"{10 - len(failures)}/10")
raise SystemExit(1 if failures else 0)
