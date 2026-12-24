#!/usr/bin/env python3
"""The balance bot's prism strike survives the weekly room-3 chamber (#203).

Weekly Endurance seed 3 (2064128759), stage 1 room 3: the goal pocket sits
behind an azure divider in a chamber whose door is an amber barrier, and
the one orb is in the chamber's right wall at tile (15,11). The second
strike is from inside at body cell (13,11), facing right. Two pilot faults
stalled the matrix there for 86,000 frames:

* Sauran learned the strike's sample offset from a hostile shot (30, 68,
  -38), so its strike spot left the chamber. Only the hero's own shot
  (EF_PLAYER_PROJ) within 8px across the firing axis may teach it.
* Wolfkin (offset -3) wanted y=91 but the chamber wall stops the body at
  y=88, 3px short, and it never swung. The orb is a whole tile: a stance
  whose sample point falls inside it fires.

Runs the bot's own prism_toggle_step under lupa with a stub cart.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
KEY_A, KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 0x01, 0x10, 0x20, 0x40, 0x80
GOAL_TAG = 0x1000
EN = 0xC100

# The room-3 chamber as the bot models it (f floor, w wall, 0 amber,
# 1 azure, o orb, g goal), read from the seed-3 trial.
CHAMBER = """\
wwwwwwwwwwwwwwwwwwww
wfffffffffffffffffff
wfffffffffffffffffff
wfffwwwwwwwwwwwwffff
wfffwfffffwffff0ffff
wfffwfffffwffff0ffff
wfffwfffffwffffwffff
wfffwfggff1ffffwffff
ffffwfggff1ffffwffff
ffffwfffffwffffwffff
wfffwfffffwffffwffff
wfffwfffffwffffoffff
wfffwfffffwffffwffff
wfffwwwwwwwwwwwwffff
wfffffffffffffffffff
wfffffffffffffffffff
wffffffffffffffffffw"""


def harness():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(f"""
        KEY_A, KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = {KEY_A}, {KEY_RIGHT}, {KEY_LEFT}, {KEY_UP}, {KEY_DOWN}
        CARD_DX, CARD_DY = {{0, 1, 0, -1}}, {{-1, 0, 1, 0}}
        DEBUG = false
        EN, TM = {EN}, 0xD000
        PRISM_CLASS_ADDR, PRISM_RAISED_ADDR, PRISM_FLIPS_ADDR = 0, 0, 0
        MEM = {{}}
        emu = {{}}
        function emu:read8(a) return MEM[a] or 0 end
        function walkable() return true end
        function body_goal_step(px, py, gx, gy)
            goal_x, goal_y = gx, gy
            return {GOAL_TAG}
        end
        function exact_body_goal_step() return nil end
        function debug_log() end
    """)
    a = BOT.index("PRISM_X0, PRISM_Y0, PRISM_W, PRISM_H")
    lua.execute(BOT[a:BOT.index("-- A Mire Spore is a proximity mine", a)])
    g = lua.globals()
    grid = lua.table()
    for y, row in enumerate(CHAMBER.splitlines()):
        for x, ch in enumerate(row):
            grid[y * 31 + x] = int(ch) if ch in "01" else "o0" if ch == "o" else ch
    g.prism_flips = lua.table_from([3, 0, 0])
    g.prism_grid_room, g.prism_grid = 3, grid
    g.prism_raised_seen = 2        # azure (gate 1) up: the inner strike is next
    # The inner strike is committed from body cell (13,10): the orb (15,11)
    # is the x+2, y+1 probe. The trial held this strike from (106,88).
    g.prism_commit = lua.table_from({"room": 3, "c": 2, "x": 13, "y": 10, "sw": 0})
    return lua


def shot(lua, slot, x, y, vx, vy, player):
    mem = lua.globals().MEM
    q = EN + slot * 28
    mem[q] = 1                              # ENT_PROJECTILE
    mem[q + 1] = 0x13 if player else 0x03   # ACTIVE|ALIVE (+PLAYER_PROJ)
    mem[q + 3], mem[q + 7] = x, y
    mem[q + 10], mem[q + 11] = vx % 256, vy % 256


def step(lua, px, py, frame=1000):
    g = lua.globals()
    g.goal_x = g.goal_y = None
    return g.prism_toggle_step(3, px, py, frame), g.goal_x, g.goal_y


def test_hostile_shot_does_not_teach_offset():
    lua = harness()
    g = lua.globals()
    g.prism_strike_until = 1000             # a strike was just fired
    # Seed-3 Sauran at the inner strike cell: a hostile shot 30px below,
    # moving straight right, used to set the offset to 30.
    shot(lua, 0, 110, 118, 3, 0, player=False)
    step(lua, 104, 88)
    assert g.prism_shot_offset["h"] == 2, (
        f"learned {g.prism_shot_offset['h']} from a hostile shot")
    # The hero's own shot beside the body still teaches it.
    shot(lua, 1, 110, 85, 3, 0, player=True)
    step(lua, 104, 88)
    assert g.prism_shot_offset["h"] == -3, g.prism_shot_offset["h"]
    # ...but not one of its own shots far across the axis (a stale spike).
    lua.globals().MEM[EN + 28 + 7] = 88 + 40
    step(lua, 104, 88)
    assert g.prism_shot_offset["h"] == -3, g.prism_shot_offset["h"]


def test_strike_fires_when_sample_is_on_the_orb_tile():
    lua = harness()
    g = lua.globals()
    g.prism_shot_offset["h"] = -3           # Wolfkin's claw
    g.prism_strike_until = -100
    # Wall-stopped at y=88: the centred spot is y=91, but the sample point
    # 88 - 3 + 4 = 89 is inside the orb's row (88..95). Swing.
    k, gx, gy = step(lua, 104, 88)
    assert k == KEY_RIGHT + KEY_A, f"did not swing on the orb tile (keys {k}, goal {gx},{gy})"
    # A stance whose sample misses the orb row still walks to line up.
    k, gx, gy = step(lua, 104, 80)
    assert k == GOAL_TAG, f"swung off the orb row (keys {k})"


def test_grid_waits_for_the_finished_chamber():
    """The cart publishes the kind a frame or more before the chamber."""
    lua = harness()
    g = lua.globals()
    lua.execute("""
        PRISM_CLASS_ADDR, ROWS = 0xD800, 0
        function walkable(t) return t ~= 2 end
        -- ROWS physical rows of the chamber are down; the rest is floor.
        function tile_at_px_read(x, y)
            local cx, cy = x / 8 - PRISM_X0, y / 8 - PRISM_Y0
            local wall = cx >= 0 and cx < 24 and (cy == 0 or cy == 21)
            return wall and cy < ROWS and 2 or 1
        end
    """)
    for rows in (0, 1, 12, 21):
        g.ROWS, g.prism_grid_room, g.prism_grid = rows, None, None
        assert g.prism_build_grid(3) is None, f"cached a chamber of {rows} rows"
    g.ROWS = 22
    assert g.prism_build_grid(3) is not None, "never read the finished chamber"


def chambers():
    """(name, grid rows, start gates, flips, solution) of prism_layout.c."""
    src = (ROOT / "src/game/prism_layout.c").read_text()
    body = src[src.index("PRISM-TEMPLATES-BEGIN"):src.index("PRISM-TEMPLATES-END")]

    def table(name):
        text = body[body.index(name + "["):]
        return [int(v, 16) for v in re.findall(r"0x[0-9A-Fa-f]+", text[:text.index("};")])]
    rows, wiring, up = re.findall(r'"([^"]{12})"', body), table("prism_gate_sw"), table("prism_gate_up")
    tiers = [int(t) for t in re.findall(r"/\* tier (\d)", body)]
    assert len(rows) == 11 * len(tiers) and len(up) == len(tiers)
    for n, tier in enumerate(tiers):
        flips = [sum(1 << g for g in range(5) if wiring[n * 5 + g] >> i & 1) for i in range(3)]
        for mirror in (False, True):
            tpl = [r[::-1] if mirror else r for r in rows[n * 11:n * 11 + 11]]
            yield (f"chamber {n} mirror {int(mirror)}", tpl, up[n], flips,
                   ("12", "121", "1213", "12321")[tier])


def test_plans_every_chamber():
    """Followed step by step, the planner plays each band's sequence."""
    count = 0
    for name, tpl, mask, flips, want in chambers():
        lua = harness()
        g = lua.globals()
        grid = lua.table()
        for y in range(31):
            for x in range(31):
                ch = "f" if 0 < x < 30 and 0 < y < 30 else "w"
                if 3 <= x < 27 and 4 <= y < 26:
                    t = tpl[(y - 4) // 2][(x - 3) // 2]
                    ch = {"#": "w", ".": "f", "G": "g"}.get(
                        t, "o" + str(int(t) - 1) if t in "123" else ord(t) - 97 if t in "abcde" else t)
                grid[y * 31 + x] = ch
        for x, y in ((12, 13), (15, 13), (15, 16), (12, 16), (29, 1), (1, 29)):
            grid[y * 31 + x] = "w"          # the burrows
        g.prism_grid, g.prism_flips, g.prism_plan_cache = grid, lua.table_from(flips), lua.table()
        x, y, struck = 1, 1, ""
        for _ in range(400):
            action, nx, ny, sw = g.prism_plan(grid, x, y, mask)
            if action is None:
                break
            if action == "strike":
                assert (nx, ny) == (x, y), name
                mask ^= flips[sw]
                struck += str(sw + 1)
                assert g.prism_body_ok(grid, x, y, mask), f"{name}: struck a gate shut on itself"
            else:
                assert abs(nx - x) + abs(ny - y) == 1, name
                x, y = nx, ny
        assert grid[(y + 1) * 31 + x + 1] == "g", f"{name}: stopped at {x, y} after {struck!r}"
        assert struck == want, f"{name}: struck {struck}, want {want}"
        count += 1
    assert count == 22, count


def main():
    for fn in (test_hostile_shot_does_not_teach_offset,
               test_strike_fires_when_sample_is_on_the_orb_tile,
               test_grid_waits_for_the_finished_chamber,
               test_plans_every_chamber):
        fn()
        print(f"  ok {fn.__name__}")
    print("[bot-prism-strike] PASS own-shot offset learning; tile-wide strike stance; waits for the chamber; plans all 22 chambers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
