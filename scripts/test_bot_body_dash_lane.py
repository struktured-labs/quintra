#!/usr/bin/env python3
"""#1561: a body-pin dash never spends itself in a wall, for any body.

The bot's body dash is an 8-pixel double tap. It used to pick "away from
the body along the major axis" and check only that one pixel of it was
legal; only giants (kind 1) went through quintra_giant_body_dash_dir,
which scores the whole 8-pixel lane. A Rope pinning Vespine to the north
wall at y=3 got UP: one pixel legal, seven into the wall (#1551's planted
scene, f879). body_dash_dir() now sends every body through the lane check.

This runs the bot's own body_dash_dir and can_step under lupa on a walled
court (border tiles 2, floor 1), for a Rope (kind 9) and a giant (kind 1):

  * pinned to each wall and corner (and three pixels short of each wall),
    with the body on the open side, the chosen dash is legal for all eight
    pixels and ends furthest from the body of the legal lanes: the larger
    gap first, then the total gap, so a sidestep along a wall opens the
    gap to the body instead of closing on its row or column;
  * wherever the away lane is open, the choice is the plain away
    direction, as before, so open-field dodging is unchanged.

Run: uv run --with lupa python scripts/test_bot_body_dash_lane.py
"""
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts" / "quintra_balance_bot.lua").read_text()

RS, TM, EN, PL = 0xC000, 0xC200, 0xC400, 0xC800
KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 0x10, 0x20, 0x40, 0x80
NAME = {KEY_RIGHT: "RIGHT", KEY_LEFT: "LEFT", KEY_UP: "UP", KEY_DOWN: "DOWN"}
STEP = {KEY_RIGHT: (1, 0), KEY_LEFT: (-1, 0), KEY_UP: (0, -1), KEY_DOWN: (0, 1)}
W, H = 160, 136
ROPE, GIANT = 9, 1

failures = []


def check(ok, label):
    print(("PASS " if ok else "FAIL ") + label)
    if not ok:
        failures.append(label)


def load_bot():
    mem = bytearray(0x10000)
    for y in range(17):
        for x in range(20):
            wall = x in (0, 19) or y in (0, 16)
            mem[TM + y * 20 + x] = 2 if wall else 1
    mem[RS + 1] = 12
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
    g.QUINTRA_ARENA_W, g.QUINTRA_ARENA_H = W, H
    return lua


def lane_legal(g, px, py, key):
    """The whole 8-pixel dash: every pixel walkable, inside the screen."""
    dx, dy = STEP[key]
    for i in range(8):
        if not g.can_step(px + dx * i, py + dy * i, key):
            return False
    ex, ey = px + dx * 8, py + dy * 8
    return 0 <= ex <= W - 16 and 0 <= ey <= H - 16


def lane_rank(px, py, key, tx, ty):
    """How far a dash ends from the body: the larger gap, then the total."""
    dx, dy = STEP[key]
    gx, gy = abs(px + 8 * dx - tx), abs(py + 8 * dy - ty)
    return (max(gx, gy), gx + gy)


def best_lanes(g, px, py, tx, ty):
    legal = [k for k in STEP if lane_legal(g, px, py, k)]
    top = max(lane_rank(px, py, k, tx, ty) for k in legal)
    return {k for k in legal if lane_rank(px, py, k, tx, ty) == top}


def naive_away(px, py, tx, ty):
    dx, dy = px - tx, py - ty
    if abs(dx) >= abs(dy):
        return KEY_RIGHT if dx >= 0 else KEY_LEFT
    return KEY_DOWN if dy >= 0 else KEY_UP


lua = load_bot()
g = lua.globals()
table = lua.eval("function(k, x, y) return {kind=k, x=x, y=y} end")

# Pinned: the hero against a wall or in a corner, the body on the open side
# and mostly "behind" her, so the plain away direction points into the wall.
PINS = [   # resting spots from can_step: N y=0, S y=112, W x=6, E x=138
    ("north wall", (119, 3), (126, 23)),     # #1551's f879 shape
    ("north wall, body to the west", (119, 3), (112, 23)),
    ("south wall", (80, 112), (86, 92)),
    ("west wall", (6, 60), (26, 66)),
    ("east wall", (138, 60), (118, 66)),
    ("NW corner", (6, 2), (19, 19)),
    ("NE corner", (138, 2), (125, 19)),
    ("SW corner", (6, 112), (19, 95)),
    ("SE corner", (138, 112), (125, 95)),
    # Three pixels short of the wall: one pixel of the away step is legal,
    # the eight-pixel dash is not. The bug's shape on every side.
    ("near south wall", (80, 109), (86, 89)),
    ("near west wall", (9, 60), (29, 66)),
    ("near east wall", (135, 60), (115, 66)),
]
for kind, label in ((ROPE, "Rope"), (GIANT, "giant")):
    for name, (px, py), (tx, ty) in PINS:
        # The pin really is a trap for the plain choice: its lane is walled.
        assert not lane_legal(g, px, py, naive_away(px, py, tx, ty)), \
            f"{name}: the plain away lane is open, not a pin"
        d = int(g.body_dash_dir(px, py, table(kind, tx, ty)))
        best = best_lanes(g, px, py, tx, ty)
        check(lane_legal(g, px, py, d) and d in best,
              f"{label} pin, {name}: dash {NAME.get(d, d)} is legal for all "
              f"8 px and ends furthest from the body (best: "
              f"{sorted(NAME[k] for k in best)})")

# Open floor: unchanged, the plain away direction (both kinds).
OFFSETS = ((20, 0), (-20, 0), (0, 20), (0, -20), (14, 6), (-6, 14),
           (10, -10), (-12, -12), (5, -18), (0, 0))
# The middle of the court, and spots near each wall whose away lane is open.
SPOTS = ((80, 60), (60, 12), (90, 100), (20, 70), (124, 50))
OPEN = [((px, py), (px + ox, py + oy)) for px, py in SPOTS for ox, oy in OFFSETS
        if lane_legal(g, px, py, naive_away(px, py, px + ox, py + oy))]
assert len(OPEN) >= 40, len(OPEN)
same = all(int(g.body_dash_dir(px, py, table(k, tx, ty)))
           == naive_away(px, py, tx, ty)
           for k in (ROPE, GIANT) for (px, py), (tx, ty) in OPEN)
check(same, f"where the away lane is open the dash is the plain away "
            f"direction, as before ({len(OPEN)} cases, Rope and giant)")

total = 2 * len(PINS) + 1
print(f"[bot-body-dash-lane] {'FAIL' if failures else 'PASS'} "
      f"{total - len(failures)}/{total}")
raise SystemExit(1 if failures else 0)
