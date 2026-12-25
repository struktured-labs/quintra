#!/usr/bin/env python3
"""The mGBA balance bot does not stop for good in two stage 9 rooms.

Lifts the bot's own Lua under lupa's 5.4. No ROM needed.

  1. #1802, a Sun Lattice with a crystal across the first beam. The board is
     stage 9 room 192, world 0x0BADF00D: every vane already has its solved
     angle and the crystal at (13, 11) stops the light. The bot stood there
     for the rest of the run. Closed loop: its keys walk a hero and fire
     shots that break the crystal or turn a vane. It must break the crystal,
     leave no vane turned, then stand still for the Obelisks. It also has to
     finish the board with vanes still to turn.
  2. #1800, the door of a beaten Warden's room. The room is empty on the next
     visit but its seal flag is set, and the way on can be the door the hero
     came in by. The bot's guard against leaving a live Warden turned every
     step back. With nobody alive the step stands; with a body alive the
     guard still turns it back.

  uv run --with lupa python scripts/test_bot_puzzle_exits.py
"""
from pathlib import Path

from lupa.lua54 import LuaRuntime

SCRIPTS = Path(__file__).resolve().parent
BOT = (SCRIPTS / "quintra_balance_bot.lua").read_text()
A, B, RIGHT, LEFT, UP, DOWN = 1, 2, 16, 32, 64, 128
KEYS = f"""KEY_A, KEY_B, KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN =
    {A}, {B}, {RIGHT}, {LEFT}, {UP}, {DOWN}"""
STEP = {RIGHT: (1, 0), LEFT: (-1, 0), UP: (0, -1), DOWN: (0, 1)}
FLOOR, WALL, PILLAR, CRYSTAL = 1, 2, 21, 22
TM, SL, EN = 0x1000, 0x2000, 0x3000
NEXT_ANG = (2, 3, 1, 0)         # sun_lattice.h SL_NEXT_ANG
# (x, y, kind, solved angle), as the cart generated the room.
BOARD = ((13, 9, 1, 2), (13, 12, 3, 1), (16, 12, 2, 0), (16, 8, 2, 1),
         (9, 8, 4, 0), (9, 3, 4, 0), (9, 12, 5, 0), (16, 3, 5, 0),
         (6, 3, 5, 0), (3, 9, 2, 1), (6, 11, 2, 3))
CRYSTAL_AT = (13, 11)
failures = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


def chunk(start, end):
    a = BOT.index(start)
    return BOT[a:BOT.index(end, a)]


def runtime(mem):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().read8 = lambda a: mem.get(int(a), 0)
    lua.execute(f"emu = {{read8 = function(_, a) return read8(a) end}} {KEYS}")
    return lua


def lattice(turned, crystal=True, frames=3000):
    """Play the board with `turned` vanes one strike short. Returns (crystal
    gone, vanes right, key of the last frame, frames until both)."""
    mem = {SL: len(BOARD)}
    for y in range(17):
        for x in range(20):
            mem[TM + y * 20 + x] = WALL if x in (0, 19) or y in (0, 16) else FLOOR
    for i, (x, y, kind, ang) in enumerate(BOARD):
        mem[TM + y * 20 + x] = PILLAR
        mem[SL + 32 + i], mem[SL + 64 + i], mem[SL + 96 + i] = x, y, kind
        mem[SL + 128 + i] = NEXT_ANG.index(ang) if i in turned else ang
        mem[SL + 160 + i] = ang
    cell = TM + CRYSTAL_AT[1] * 20 + CRYSTAL_AT[0]
    mem[SL + 192], mem[SL + 193] = CRYSTAL_AT if crystal else (255, 255)
    if crystal:
        mem[cell] = CRYSTAL
    lua = runtime(mem)
    lua.execute(f"""
        TM, SL_N, SL_X, SL_Y = {TM}, {SL}, {SL + 32}, {SL + 64}
        SL_KIND, SL_ANG, SL_SOLVED = {SL + 96}, {SL + 128}, {SL + 160}
        SL_CRYSTAL_X, SL_CRYSTAL_Y = {SL + 192}, {SL + 193}
        QUINTRA_ARENA_W, QUINTRA_ARENA_H, CLASS, DEBUG = 160, 136, 3, false
        function tile_at_px(x, y)
            return read8(TM + (y // 8) * 20 + x // 8)
        end
        function walkable(t) return t == {FLOOR} end
        -- Open floor: go across, then along.
        function body_goal_step(px, py, gx, gy)
            if px ~= gx then return px < gx and KEY_RIGHT or KEY_LEFT end
            if py ~= gy then return py < gy and KEY_DOWN or KEY_UP end
            return nil
        end
        exact_body_goal_step = body_goal_step
        target_step = body_goal_step
    """)
    lua.execute(chunk("local SLK_VANE = 2", "-- Prism Toggle (kind 6"))
    step = lua.globals().sun_lattice_step
    px, py, face, held, done, key = 72, 60, DOWN, 0, None, 0
    for frame in range(frames):
        key = int(step(192, px, py, frame) or 0)
        for k, (dx, dy) in STEP.items():
            if key & k:
                face, px, py = k, px + dx, py + dy
        if key & A and not held & A:            # a shot down the facing lane
            dx, dy = STEP[face]
            x, y = px + 6, py + 6
            while mem[TM + y // 8 * 20 + x // 8] == FLOOR:
                x, y = x + dx, y + dy
            hit = (x // 8, y // 8)
            if hit == CRYSTAL_AT and mem[cell] == CRYSTAL:
                mem[cell] = FLOOR
            for i, (fx, fy, kind, _) in enumerate(BOARD):
                if (fx, fy) == hit and kind == 2:
                    mem[SL + 128 + i] = NEXT_ANG[mem[SL + 128 + i]]
        held = key
        right = all(mem[SL + 128 + i] == f[3] for i, f in enumerate(BOARD))
        if done is None and right and mem[cell] == FLOOR:
            done = frame
    return mem[cell] == FLOOR, right, key, done


def warden_door(bodies, back, px, key):
    """The keys the Warden guard leaves of `key` at x `px`."""
    mem = {0x100: 1, 0x206: (back + 2) % 4}
    for i in range(bodies):
        mem[EN + i * 28], mem[EN + i * 28 + 1] = 2, 1
        mem[EN + i * 28 + 3], mem[EN + i * 28 + 7] = 40, 40
    lua = runtime(mem)
    lua.execute(f"""
        EN, RS, SEALED, world_mode = {EN}, 0x200, 0x100, 0
        QUINTRA_ARENA_W, QUINTRA_ARENA_H = 248, 248
        function current_room_is_warden() return true end
    """)
    lua.execute(chunk("function hostile_count_near(", "-- Boss timing must not"))
    lua.execute("function guard(px, py, keys)\n"
                + chunk("    -- Sealed encounters deliberately leave",
                        "    -- A is both the attack button")
                + "\nreturn keys end")
    return int(lua.globals().guard(px, 60, key))


def main():
    for turned, what in (((), "every vane right"), ((2, 10), "two vanes to turn")):
        broke, right, key, at = lattice(turned)
        check(broke and right and key == 0 and at is not None,
              f"#1802 {what}: crystal broken {broke}, vanes right {right}, "
              f"done at frame {at}, then stands still ({key})")
    _, right, key, at = lattice((), crystal=False, frames=60)
    check(right and key == 0 and at == 0, "a lattice with no crystal: stands still at once")
    # Room 201: east door, x 206..209. Room 205: west door, x 5..8.
    for back, px, key, wrong, name in ((1, 208, RIGHT, LEFT, "201's east"),
                                       (3, 5, LEFT, RIGHT, "205's west")):
        got = warden_door(0, back, px, A + key)
        check(got == A + key, f"#1800 room {name} door, nobody alive: goes out ({got})")
        got = warden_door(1, back, px, A + key)
        check(got == A + wrong, f"room {name} door, a body alive: turned back ({got})")
    launcher = (SCRIPTS / "run_balance_bot.sh").read_text()
    for axis in "XY":
        check(f'QUINTRA_SL_CRYSTAL_{axis}_ADDR="$SL_CRYSTAL_{axis}"' in launcher
              and f"DEF _sl_crystal_{axis.lower()} " in launcher,
              f"the launcher passes sl_crystal_{axis.lower()}")
    if failures:
        raise SystemExit(f"[bot-puzzle-exits] FAIL {len(failures)}")
    print("[bot-puzzle-exits] PASS the crystal is broken and a beaten Warden's door is used")


if __name__ == "__main__":
    main()
