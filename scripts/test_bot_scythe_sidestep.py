#!/usr/bin/env python3
"""The balance bot leaves the Reaper's scythe lane on a side it can reach (#603).

The Stage Reaper's mortal scythe cuts the hero to one heart. Two traces on
main lost a whole run to it:

* miniboss_escorts (Vespine, Easy, seed 2064128569, f7298): a dash at
  f7264 still held the bot's dodge cooldown when the scythe came, so the
  in-flight dodge could not fire and the route walked into the lane. The
  bot now sidesteps on foot while the cooldown runs, and holds that side
  until the scythe is past (from beside the lane it reads clear, and the
  route stepped straight back in).
* In a corner (hero at the top wall, scythe climbing its column) the side
  "the hero leans to" was the wall. The fallback flipped sides every frame
  as the hero moved 1 px, and the lane never cleared.
* vespine_mirror_moth (stage-4 court): a diagonal scythe looked clear to
  the west at the cast but drifted west as it climbed; the dash west ran
  into its path against the wall.

This pins mortal_side_key under lupa with a walled arena: it simulates
each side with the scythe in flight, picks the one it hits latest (a tie
to the reachable side needing fewer pixels), and the choice is stable
across the pixels a sidestep walks. The mGBA contracts test_miniboss_escorts.sh
and test_sauran_edge_lane.sh cover the hold in the live loop.
"""
from __future__ import annotations

from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 0x10, 0x20, 0x40, 0x80
NAMES = {KEY_RIGHT: "RIGHT", KEY_LEFT: "LEFT", KEY_UP: "UP", KEY_DOWN: "DOWN"}
ARENA_W, ARENA_H = 160, 136


def policy(min_x: int = 0):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(f"""
        KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = {KEY_RIGHT}, {KEY_LEFT}, {KEY_UP}, {KEY_DOWN}
        -- Arena bounds only, as can_step's first test (16x16 champion).
        function can_step(px, py, key)
            local nx, ny = px, py
            if key == KEY_RIGHT then nx = nx + 1 elseif key == KEY_LEFT then nx = nx - 1
            elseif key == KEY_DOWN then ny = ny + 1 elseif key == KEY_UP then ny = ny - 1 end
            return nx >= {min_x} and ny >= 0 and nx <= {ARENA_W - 16} and ny <= {ARENA_H - 16}
        end
    """)
    a = BOT.index("SCYTHE_SIZE = ")
    lua.execute(BOT[a:BOT.index("function quintra_projectile_dash_dir", a)])
    return lua


def side(lua, px, py, sx, sy, vx, vy, hit_in=16):
    t = lua.table_from({"x": sx, "y": sy, "vx": vx, "vy": vy, "hit_in": hit_in})
    return lua.globals().mortal_side_key(px, py, t)


def test_corner_takes_the_open_side_and_keeps_it():
    lua = policy()
    # The corner trace: hero against the top and east walls, scythe below
    # climbing the hero's column. East is the wall at every pixel of the
    # walk west; the old lean rule answered RIGHT at x=141..144.
    for px in range(ARENA_W - 16 - 4, ARENA_W - 16 + 1):
        k = side(lua, px, 0, 144, 21, 0, -2)
        assert k == KEY_LEFT, f"x={px}: {NAMES.get(k, k)}, not LEFT (east is a wall)"


def test_open_field_takes_the_shorter_side():
    lua = policy()
    # miniboss_escorts f7279: scythe at y=53 flying east, hero feet y 50..56.
    # Up clears it in 3 px, down needs 13.
    assert side(lua, 138, 41, 102, 53, 2, 0) == KEY_UP
    # Same lane, hero lower: down is now shorter.
    assert side(lua, 138, 52, 102, 53, 2, 0) == KEY_DOWN


def test_wall_above_goes_down():
    lua = policy()
    # Hero at y=2, scythe at y=12: up needs 5 px but the wall leaves 2.
    assert side(lua, 60, 2, 20, 12, 2, 0) == KEY_DOWN


def test_diagonal_scythe_is_met_where_it_will_cross():
    lua = policy(min_x=6)
    # vespine_mirror_moth f5831: hero (11,0) by the west wall (x=6), scythe
    # at (29,45) flying (-1,-2). It looked clear to the west, but it drifts
    # west as it climbs and crosses the hero's row at x~13: the dash west
    # pinned the hero to the wall in its path and cost 14 HP.
    k = side(lua, 11, 0, 29, 45, -1, -2)
    assert k == KEY_RIGHT, f"{NAMES.get(k, k)}, not RIGHT (west is the scythe's path)"


def main() -> int:
    tests = [test_corner_takes_the_open_side_and_keeps_it,
             test_open_field_takes_the_shorter_side, test_wall_above_goes_down,
             test_diagonal_scythe_is_met_where_it_will_cross]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"[bot-scythe-sidestep] PASS {len(tests)} checks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
