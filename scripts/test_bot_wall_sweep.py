#!/usr/bin/env python3
"""#1513: Wolfkin's bot answers a body inside its own box at a wall with the Sweep.

A Fang Stab starts at the body edge, so it cannot reach a body that shares the
hero's box, and at a wall the bot's inward step walks into that body. A Hornet
parked 5-9 px below Wolfkin at the north wall of stage-1 room 27 stung it from
14 HP to 0 that way. The Sweep (A with no direction) covers the body.

This lifts the bot's wall rule out of its frame loop and runs it under lupa:

  * at each of the four walls, for every body up to 12 px away in the wall's
    strip, the bot pulses A alone: pressed four frames in eight, so each swing
    is a fresh press, and never a direction;
  * the Echo Guard's and Shard Crab's counter, and any weapon but the Fang, are unchanged;
  * on the cartridge, with the bot's own keys and a Hornet held still inside
    the hero's box, the Hornet loses HP at every wall. A stab in any of the
    four directions leaves it whole, which is why the rule exists.

Run: uv run --with pyboy==2.7.0 --with lupa python scripts/test_bot_wall_sweep.py
"""
from pathlib import Path

from lupa import LuaRuntime

from test_will_max import ENTITIES, ENTITY_SIZE, PLAYER, addr, boot, clear_arena, put16
from test_wolfkin_longsword import spawn_foe

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
RS, TM, EN, PL = 0xC000, 0xC200, 0xC400, 0xC800
A, RIGHT, LEFT, UP, DOWN = 1, 0x10, 0x20, 0x40, 0x80
BUTTON = {A: "a", RIGHT: "right", LEFT: "left", UP: "up", DOWN: "down"}
W, H = 160, 136
HORNET = 2
# Wall: a hero standing against it, and the way off it.
WALLS = {"north": (72, 2, DOWN), "south": (72, H - 18, UP),
         "west": (2, 60, RIGHT), "east": (W - 18, 60, LEFT)}


def rule():
    """The wall rule alone: everything the loop decided before it is `keys`."""
    mem = bytearray(0x10000)
    mem[TM:TM + 340] = bytes([1]) * 340        # open floor, as clear_arena leaves it
    mem[RS + 1] = 12
    env = {"QUINTRA_RS_ADDR": str(RS), "QUINTRA_TM_ADDR": str(TM),
           "QUINTRA_EN_ADDR": str(EN), "QUINTRA_PL_ADDR": str(PL), "QUINTRA_BOT_CLASS": "0"}
    lua = LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    g.py_read8 = lambda a: mem[int(a) & 0xFFFF]
    g.py_getenv = env.get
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
    start = BOT.index("    edge_hazard_crossing = false\n    if target and world_mode == 0")
    body = BOT[start:BOT.index("    -- #928: a live mortal scythe overrides", start)]
    lua.execute(BOT[:BOT.index("while frames < LIMIT do")] + """
        function wall_rule(px, py, kind, tx, ty, keys, frames, fang)
            local world_mode, shake_phase, sigil_pixel_active = 0, 0, false
            local held_style = fang and "claw" or "other"
            local target = {x = tx, y = ty, kind = kind, giant = 0}
            FANG_LANE = fang
""" + body + "\n            return keys\n        end")
    g.QUINTRA_ARENA_W, g.QUINTRA_ARENA_H = W, H
    return g.wall_rule


def in_strip(wall, x, y):
    """The body stands in the hero's own strip along this wall."""
    return {"north": y <= 12, "south": y >= H - 20,
            "west": x <= 12, "east": x >= W - 28}[wall]


def check_keys(decide):
    checked = 0
    for wall, (px, py, inward) in WALLS.items():
        for ox in range(-12, 13):
            for oy in range(-12, 13):
                x, y = px + ox, py + oy
                if not (0 <= x <= W - 8 and 0 <= y <= H - 8 and in_strip(wall, x, y)):
                    continue
                # Whatever the loop wanted: here, a stab further into the wall.
                keys = [decide(px, py, HORNET, x, y, A + inward, f, True) for f in range(16)]
                assert set(keys) == {0, A}, (
                    f"{wall} wall, body at {ox:+d},{oy:+d}: keys {sorted(set(keys))}, "
                    "want the Sweep: A alone, pulsed")
                presses = sum(b == A and a == 0 for a, b in zip(keys, keys[1:] + keys[:1]))
                assert keys.count(A) == 8 and presses == 2, f"{wall}: pulse {keys}"
                checked += 1
        near = (px + 8, py) if inward in (UP, DOWN) else (px, py + 8)      # along the wall
        assert decide(px, py, HORNET, *near, A, 0, False) == inward, (
            f"{wall}: a weapon that is not the Fang steps off the wall")
        for kind in (18, 30):
            got = {decide(px, py, kind, *near, UP, f, True) for f in range(8)}
            assert got == {UP}, f"{wall}: kind {kind} keeps its own counter, got {got}"
    return checked


def fight(pb, wall, offset, keys_at, frames=64):
    """HP the Hornet loses while both bodies are held in this pose."""
    px, py, _ = WALLS[wall]
    clear_arena(pb)
    x, y = px + offset[0], py + offset[1]
    foe = spawn_foe(pb, x, y, hp=60, eid=HORNET)
    slot = (foe - ENTITIES) // ENTITY_SIZE
    for name in ("_enemy_status_kind", "_enemy_status_ticks", "_enemy_status_aux"):
        pb.memory[addr(name) + slot] = 0
    for f in range(frames):
        put16(pb, PLAYER + 9, px)
        put16(pb, PLAYER + 11, py)
        pb.memory[PLAYER + 2] = pb.memory[PLAYER + 1] - 1      # alive, no full-HP beam
        put16(pb, foe + 3, x)
        put16(pb, foe + 7, y)
        keys = int(keys_at(px, py, x, y, f))
        for bit, button in BUTTON.items():
            (pb.button_press if keys & bit else pb.button_release)(button)
        pb.tick(1)
    for button in BUTTON.values():
        pb.button_release(button)
    pb.tick(30)
    return 60 - pb.memory[foe + 14]


def main():
    decide = rule()
    checked = check_keys(decide)
    pb = boot(0)
    try:
        cuts = []
        for wall, (px, py, inward) in WALLS.items():
            off = {RIGHT: (1, 0), LEFT: (-1, 0), DOWN: (0, 1), UP: (0, -1)}[inward]
            along = (off[1], off[0])
            for (dx, dy), gap in ((d, g) for d in (off, along) for g in (5, 7, 9)):
                pose = (gap * dx, gap * dy)
                if not in_strip(wall, px + pose[0], py + pose[1]):
                    continue
                cut = fight(pb, wall, pose, lambda px, py, x, y, f: decide(
                    px, py, HORNET, x, y, A + inward, f, True))
                assert cut >= 4, f"{wall} wall, body at {pose}: the bot's keys cut {cut} HP"
                cuts.append(cut)
        for way in (RIGHT, LEFT, UP, DOWN):
            cut = fight(pb, "north", (0, 7), lambda px, py, x, y, f: way + (A if f % 8 < 4 else 0))
            assert cut == 0, f"a stab {BUTTON[way]} reached the body inside the box ({cut} HP)"
    finally:
        pb.stop(save=False)
    print(f"[bot-wall-sweep] PASS: {checked} poses at four walls answer with the Sweep; "
          f"in {len(cuts)} of them on the cartridge it cuts a Hornet by "
          f"{min(cuts)}-{max(cuts)} HP in 64 frames, "
          "and no stab touches it")


if __name__ == "__main__":
    main()
