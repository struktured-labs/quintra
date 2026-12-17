#!/usr/bin/env python3
"""The balance bot's seam rule never parks the hero on an unreachable seam (#1424).

Large dungeon courts are crossed by an authored seam. When the target is in
the other half, wide_court_seam_step walks the hero to a fixed seam point
first: (72,136) going south. Void Sanctum room 206 (final-sigil hold 7 on
#1418) put a spike wheel's hub pillar on that point. body_goal_step answers 0
both at its goal and when no step leads there, so the seam rule returned 0
every frame and Picsean stood at (58,112) for 46k frames beside a Nox
Basilisk at full HP. The seam branch sits in front of the bot's no-damage
recovery, so that recovery never ran either.

This loads the bot's own functions (everything above its boot block) under
lupa, on room 206's tilemap as the cart had it mid-stall (rows below,
captured with mGBA from the hold-7 run on #1418 @ 8fa11cb9a), and checks:

* the fixture: the seam point is under the hub pillar and body_goal_step
  answers 0 for it from the stall spot;
* the fix: the seam rule hands the chase back (not 0) from that spot;
* the game side: the room is fine. From the stall spot the bot's exact
  firing-lane search reaches a cardinal lane on the Basilisk at every spot
  it held during the stall, so the body is reachable and hittable, around
  the wheel rather than through it.

Red on the pre-#1424 bot (the seam rule returns 0).
"""
from __future__ import annotations

import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
TM, WB, WX, RS = 0xC800, 0xCA00, 0xCC00, 0xCE00
KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 16, 32, 64, 128
BGT_PILLAR = 21
HERO = (58, 112)          # where the hero stood for 46k frames
BASILISK = (56, 167)      # the Nox Basilisk's top-left at the capture
SEAM_SOUTH = (72, 136)    # wide_court_seam_step's southbound seam point
RANGED_REACH = 140        # the flank recovery's range for a ranged kit
# Spots the Basilisk held during the stall (the hold-7 observation trace).
ROAM = [(56, 167), (56, 160), (62, 184), (49, 192), (72, 185), (80, 160),
        (80, 175), (80, 198), (80, 220), (72, 224), (80, 224)]

# Room 206, 31x31 tiles, one hex byte a tile (low seven bits).
ROOM_206 = [
    "02020202020202020202020202020202027d7d020202020202020202020202",
    "02011313151513131301010101010101010101011515151515151515151502",
    "02130101151517170101010101010101010101011515151515151515151502",
    "02130101151501010101010101010115010113011513010101010115151502",
    "02130101171601010101010101010115010113011501010101010115151502",
    "02130101010101010101010113131317010101010101010101131316010102",
    "02130101010101010101011313131313010101010101010101010101010102",
    "02010101010101010101011313130101010101010101010101010101010102",
    "03010101010101010101010101010101010101010101010101010101010103",
    "03010101010101010101010101010101010101010101010101010101010103",
    "02010101010113131301010101010101010113010808010101010101131302",
    "02010101011313131301010101010101010113010808010101010113131302",
    "02010101131613130101010101010113010101010101010101131313130102",
    "02010101150101010101010101131315010101010101011313131301010102",
    "02010101130101010101010101131313010101010101131313010101010102",
    "02011313130101010101010101131301151515011513131515151515151502",
    "02010101011a1a1a1515010101010101010101151313151515151515151502",
    "7d010113010101011515010101150101150113151501010101011515151502",
    "7d010101010101010101010101150101151313130101010101131315151502",
    "02131301010101010101010101010101010101010101010101010101010102",
    "02130101010101010101010101010101010101010101010101010101010102",
    "02130101151513131301010101151313130101010113131301010101151502",
    "02010101171713130101010101151313150101011313130101010101151502",
    "02010101011313130101010113151301150101131313010101011313150102",
    "02010101011313010101011313150101150113131301010101011601010102",
    "02010101131301010101011313150101151313130101010101011601010102",
    "02010113131305050101011301150101151313010101010101010101010102",
    "02010113130105050101011301150101151301010101130101011301010102",
    "7d1f1f131f1f01010101010101151515151515150113150101011301010102",
    "7d1f1f131f1f01011301010101151515151515151515150101010101010102",
    "020202027d7d02020202020202020202020202020202020202020202020202",
]


def load_bot() -> LuaRuntime:
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute("""
        pymem = {}
        emu, console, callbacks = {}, {}, {}
        function emu:read8(a) local v = pymem[a]; if v == nil then return 0 end; return v end
        function emu:currentFrame() return 1000 end
        function console:log(s) end
        function callbacks:add() end
        -- The bot keeps its WRAM addresses in locals read from the env.
        local real_getenv = os.getenv
        local fake = {QUINTRA_TM_ADDR = "51200", QUINTRA_WORLD_BOTTOM_ADDR = "51712",
                      QUINTRA_WORLD_EXT_ADDR = "52224", QUINTRA_RS_ADDR = "52736"}
        os.getenv = function(k) if fake[k] then return fake[k] end return real_getenv(k) end
    """)
    lua.execute(BOT[:BOT.index("\n-- Boot, choose a class, start a fresh run.")])
    g = lua.globals()
    g.QUINTRA_ARENA_W, g.QUINTRA_ARENA_H = 248, 248
    lua.execute("tile_cache, tile_cache_w, tile_cache_h = {}, -1, -1")
    mem = g.pymem
    for y, row in enumerate(ROOM_206):
        for x in range(31):
            t = int(row[2 * x:2 * x + 2], 16)
            if y >= 17:
                mem[WB + (y - 17) * 31 + x] = t
            elif x >= 20:
                mem[WX + y * 11 + (x - 20)] = t
            else:
                mem[TM + y * 20 + x] = t
    mem[RS + 11] = 8   # Void Sanctum
    return lua


def main() -> int:
    assert len(ROOM_206) == 31 and all(len(r) == 62 for r in ROOM_206)
    lua = load_bot()
    g = lua.globals()
    results = []
    sx, sy = SEAM_SOUTH
    hub = [(x, y) for y in range(sy // 8, (sy + 15) // 8 + 1)
           for x in range(sx // 8, (sx + 15) // 8 + 1)
           if int(ROOM_206[y][2 * x:2 * x + 2], 16) == BGT_PILLAR]
    results.append((f"fixture: the seam point {SEAM_SOUTH} sits on the wheel's hub "
                    f"pillar (tiles {hub})", len(hub) >= 1))
    to_seam = g.body_goal_step(*HERO, *SEAM_SOUTH)
    results.append((f"fixture: body_goal_step from {HERO} to the seam is 0 "
                    f"(got {to_seam})", to_seam == 0))
    seam = g.wide_court_seam_step(*HERO, *BASILISK)
    results.append((f"seam rule hands the chase back instead of 0 (got {seam})",
                    seam != 0))
    step, ready = g.fold_star_pixel_step(206, *HERO, *BASILISK, 0, RANGED_REACH)
    results.append((f"the flank recovery walks toward a firing lane (first step "
                    f"{step})", step not in (None, 0)))
    lanes = [pos for pos in ROAM
             if g.target_has_reachable_lane(*HERO, *pos, RANGED_REACH)]
    results.append((f"the Basilisk has a reachable cardinal lane at each of its "
                    f"{len(ROAM)} traced spots ({len(lanes)})", lanes == ROAM))
    for label, ok in results:
        print(f"  {'PASS' if ok else 'FAIL'} {label}")
    passed = sum(ok for _, ok in results)
    verdict = "PASS" if passed == len(results) else "FAIL"
    print(f"[bot-seam-goal] {verdict} {passed}/{len(results)}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
