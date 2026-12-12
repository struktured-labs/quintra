#!/usr/bin/env python3
"""The bot's tile cache and one-pixel-per-tile lanes answer exactly (#1001).

The stage-9 victory contracts (test_final_sigil_controller.sh,
test_picsean_victory_replay.sh) timed out at CI's 900 s because a firing-lane
search calls projectile_lane_clear per BFS node. It walked the lane pixel by
pixel, so room 213 alone cost ~25 ms of host time a frame. tile_at_px is
constant inside an 8x8 tile, so the bot now reads one pixel per tile, plus
the arena edge when that falls inside a tile (lane_next_px).

This runs the bot's own tile_at_px (cached), tile_at_px_read, walkable,
projectile_lane_clear and lane_next_px under lupa, against a reference that
reads every pixel fresh. The
tilemaps are random, on the compact room, a 224-px boss arena, a 248-px
field and an odd-sized arena whose edge falls inside a tile.
"""
from __future__ import annotations

import random
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
TM, WB, WX, RS = 0xC800, 0xCA00, 0xCC00, 0xCE00
KEYS = {"RIGHT": 16, "LEFT": 32, "UP": 64, "DOWN": 128}

REFERENCE = """
function reference_tile(x, y)
    if x < 0 or x >= QUINTRA_ARENA_W or y < 0 or y >= QUINTRA_ARENA_H then return 0 end
    return tile_at_px_read(x, y)
end

function reference_lane_clear(px, py, ex, ey, aim)
    local sx, sy = px + 6, py + 6
    local gx, gy = ex + 4, ey + 4
    if aim == KEY_LEFT or aim == KEY_RIGHT then
        if py + 9 <= ey or ey + 6 <= py + 2 then return false end
        for x = math.min(sx, gx), math.max(sx, gx) do
            if not walkable(reference_tile(x, sy)) then return false end
        end
        return true
    end
    if px + 9 <= ex or ex + 6 <= px + 2 then return false end
    for y = math.min(sy, gy), math.max(sy, gy) do
        if not walkable(reference_tile(sx, y)) then return false end
    end
    return true
end
"""


def function_source(name: str) -> str:
    a = BOT.index(f"function {name}(")
    return BOT[a:BOT.index("\nend\n", a) + 5]


def bot(arena_w: int, arena_h: int, seed: int):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(f"""
        pymem = {{}}
        TM, WB, WX, RS = {TM}, {WB}, {WX}, {RS}
        KEY_RIGHT, KEY_LEFT = {KEYS['RIGHT']}, {KEYS['LEFT']}
        KEY_UP, KEY_DOWN = {KEYS['UP']}, {KEYS['DOWN']}
        QUINTRA_ARENA_W, QUINTRA_ARENA_H = {arena_w}, {arena_h}
        emu = {{}}
        function emu:read8(a)
            local v = pymem[a]; if v == nil then return 0 end; return v
        end
    """)
    lua.execute("tile_cache, tile_cache_w, tile_cache_h = {}, -1, -1")
    for name in ("walkable", "tile_at_px", "tile_at_px_read",
                 "projectile_lane_clear", "lane_next_px"):
        lua.execute(function_source(name))
    lua.execute(REFERENCE)
    mem = lua.globals().pymem
    rng = random.Random(seed)
    # Mostly floor (1), some wall (0/2/5): long lanes cross both.
    tiles = [1, 1, 1, 1, 1, 3, 0, 2, 5]
    for base, n in ((TM, 20 * 17), (WB, 31 * 14), (WX, 11 * 31)):
        for i in range(n):
            mem[base + i] = rng.choice(tiles)
    mem[RS + 11] = rng.choice([0, 1])
    return lua, rng


def main() -> int:
    results = []
    for arena_w, arena_h in ((160, 136), (224, 136), (248, 248), (203, 141)):
        for seed in range(3):
            lua, rng = bot(arena_w, arena_h, seed)
            g = lua.globals()
            pixels = [(x, y) for y in range(-8, arena_h + 8)
                      for x in range(-8, arena_w + 8)]
            rng.shuffle(pixels)  # fill the per-cell cache in a random order
            bad = sum(g.tile_at_px(x, y) != g.reference_tile(x, y) for x, y in pixels)
            results.append((f"{arena_w}x{arena_h} seed {seed}: cached tile_at_px == "
                            f"a fresh read on all {len(pixels)} pixels", bad == 0))
            mismatches = clears = 0
            for _ in range(4000):
                px = rng.randrange(-12, arena_w + 4)
                py = rng.randrange(-12, arena_h + 4)
                if rng.random() < 0.5:  # a lane-aligned target, so lanes are tested
                    ex, ey = rng.randrange(-8, arena_w + 8), py + rng.randrange(-4, 4)
                    aim = KEYS["RIGHT"] if ex + 4 > px + 6 else KEYS["LEFT"]
                else:
                    ex, ey = px + rng.randrange(-4, 4), rng.randrange(-8, arena_h + 8)
                    aim = KEYS["DOWN"] if ey + 4 > py + 6 else KEYS["UP"]
                got = g.projectile_lane_clear(px, py, ex, ey, aim)
                want = g.reference_lane_clear(px, py, ex, ey, aim)
                clears += bool(want)
                mismatches += got != want
            results.append((f"{arena_w}x{arena_h} seed {seed}: 4000 lanes, "
                            f"{clears} clear, {mismatches} mismatches",
                            mismatches == 0 and 0 < clears < 4000))
    edge = function_source("lane_next_px")
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(edge)
    nxt = lua.globals().lane_next_px
    results.append(("lane_next_px stops at the tile edge and an in-tile arena edge",
                    (nxt(0, 160), nxt(7, 160), nxt(8, 160), nxt(200, 203),
                     nxt(203, 203), nxt(-3, 160)) == (8, 8, 16, 203, 208, 0)))
    for label, ok in results:
        print(f"  {'PASS' if ok else 'FAIL'} {label}")
    passed = sum(ok for _, ok in results)
    verdict = "PASS" if passed == len(results) else "FAIL"
    print(f"[bot-lane-clear] {verdict} {passed}/{len(results)}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
