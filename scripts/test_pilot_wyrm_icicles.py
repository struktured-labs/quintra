#!/usr/bin/env python3
"""The arena pilot steps off the Frost Wyrm's icicle marks in Act III (#1628).

Live ROM, closed loop: the real run_pyboy_checkpoints.controller_action
reads QuintraPyBoyEnv observations of the stage-4 Colossus arena (the
Picsean boss checkpoint) and its pad drives the cart.

From Act II the wyrm drops two aimed icicles 16 px apart on the hero's
row (frost_wyrm.c icicles_start); one hits a hero whose centre is within
8 px of its mark. The pilot used to take the first step whose spot was
12 px clear of every mark. Under the stuck head (the surfacing's open
jaw, where the pilot shoots), Down failed that test and Up walked into the
body: the cart refuses the press, so the hero stood on the mark with no
key until the icicle fell (QA soak: Picsean and Corvin, room 86).

  1. Stuck head: the body surfaced at the eyes, the hero under the jaw
     where the pilot fires, two aimed marks on its row.
  2. Submerged: the eyes glide, the hero under them, the same marks.
  3. Submerged, the hero against the south wall: Down is no step.
  4. Stuck head low in the arena, the hero against the south wall: Down
     is the wall, Up is the body (the statue box, drawn to VRAM only).
Control: a hero that stands there is struck. Pilot: not struck, and after
its first tick on a mark it is never still there (no pad, or a pad the
cart refuses) until it has stepped clear.

Also the mGBA balance bot's copy (quintra_balance_bot.lua wyrm_mark_step,
under lupa): the same pose, the body standing, picks Down, never Up.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy --with lupa python scripts/test_pilot_wyrm_icicles.py
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as rpc  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
STATE = Path(os.environ.get("QUINTRA_STAGE_STATE_DIR", ROOT / "tmp/stage-states")) \
    / "quintra-stage-04-boss-picsean.pyboy"
NOI = ROM.with_suffix(".noi").read_text()
SYM = {m.group(1): int(m.group(2), 16)
       for m in re.finditer(r"DEF (\S+) 0x([0-9A-Fa-f]+)", NOI)}
HDR = (ROOT / "src/game/frost_wyrm.h").read_text()


def const(name):
    return int(re.search(rf"#define {name} +(\d+)", HDR).group(1))


WM_STUCK, WM_GLIDE, WM_CRACK = const("WM_STUCK"), const("WM_GLIDE"), const("WM_CRACK")
ICICLE_TICKS = const("WY_ICICLE_TICKS")
KIT_MARKER = 0xD1           # bullet_kit.h, ai_data[6]
EN, PL = SYM["_entities"], SYM["_player"]
HP, IFRAMES = PL + 2, PL + 15
WILL = PL + 48          # player.will_level (the observation's will_level)
WY = {n: SYM[f"_wy_{n}"] for n in ("mode", "sunk", "eye_x", "eye_y", "eye_hits",
                                  "tx", "ty", "open", "t", "ic_x", "ic_y", "ic_t")}
# The QA soak's park: the pose it stood on, the eyes it stood under.
HERO = (94, 93)
EYES = (95, 76)
# The marks it stood on: dropped on its row two pixels lower, so the old
# 12 px test failed Down (10 px off) and passed Up, into the body.
SOAK_MARKS = ((102, 107), (118, 107))
# The first cart tick on a fresh mark is the pilot's reaction (a player's
# too); main's pilot stood 35, the evade layer blind to marks 5-18.
REACT_TICKS = 1
failures = 0


def check(ok, msg):
    global failures
    print(("PASS " if ok else "FAIL ") + msg)
    failures += not ok


def put16(mem, at, v):
    mem[at], mem[at + 1] = v & 0xFF, (v >> 8) & 0xFF


def boss(mem):
    return EN + mem[SYM["_large_boss_index"]] * 28


def safe(mem):
    mem[HP] = 10
    mem[IFRAMES] = 60
    for k in range(3):
        mem[WY["ic_t"] + k] = 0
    # Nor the ice curtains (#1766): the pilot rightly waits in their gap.
    for i in range(32):
        e = EN + i * 28
        if mem[e] == 1 and mem[e + 23] == KIT_MARKER:
            mem[e] = mem[e + 1] = 0


def act_three(env):
    """Load the arena and drop the wyrm to Act III, the eyes gliding."""
    env.load_state(STATE)
    pb, mem = env.pb, env.pb.memory
    for _ in range(5):
        pb.tick()
    b = boss(mem)
    mem[b + 14] = mem[b + 23] // 2 - 1
    for _ in range(400):
        safe(mem)
        pb.tick()
        if mem[WY["sunk"]] and mem[WY["mode"]] == WM_GLIDE:
            return
    raise AssertionError("the wyrm never went under the ice")


# The arena's south wall: the pilot's lowest goal row (WYRM_ARENA_H - 24).
SOUTH = (HERO[0], rpc.WYRM_ARENA_H - 24)
EYES_LOW = (95, 100)        # the body surfaces at ty 9: its foot meets SOUTH
pose, eyes = HERO, EYES


def place(mem):
    put16(mem, PL + 9, pose[0])
    put16(mem, PL + 11, pose[1])
    mem[WY["eye_x"]], mem[WY["eye_y"]] = eyes


def stuck(env):
    """The body surfaces at the eyes (a crack's last tick) and sticks."""
    pb, mem = env.pb, env.pb.memory
    mem[WY["mode"]], mem[WY["t"]] = WM_CRACK, 1
    for _ in range(120):
        safe(mem)
        place(mem)
        pb.tick()
        if not mem[WY["sunk"]]:
            break
    for _ in range(2):                       # the surfacing settles a frame on
        safe(mem)
        pb.tick()
    assert not mem[WY["sunk"]] and mem[WY["mode"]] == WM_STUCK, (
        f"no surfacing: sunk {mem[WY['sunk']]} mode {mem[WY['mode']]}")
    place(mem)


def submerged(env):
    pb, mem = env.pb, env.pb.memory
    for _ in range(2):
        safe(mem)
        place(mem)
        mem[WY["mode"]], mem[WY["t"]] = WM_GLIDE, 2
        pb.tick()
    assert mem[WY["sunk"]], "not under the ice"


def hold(env, name):
    """Hold the wyrm in its mode while the icicles fall."""
    mem = env.pb.memory
    if name.startswith("submerged"):
        mem[WY["mode"]], mem[WY["t"]] = WM_GLIDE, 2
        mem[WY["eye_x"]], mem[WY["eye_y"]] = eyes
    else:
        mem[WY["mode"]], mem[WY["t"]], mem[WY["open"]] = WM_STUCK, 2, 60


def plant(mem):
    """Act II+'s two aimed icicles (icicles_start, k < aimed), dropped on
    the hero's row while it stood 2 px lower: the soak's marks."""
    x, y = pose[0] + 8, pose[1] + 14
    for k, mx in enumerate((x, x + 16)):
        mem[WY["ic_x"] + k], mem[WY["ic_y"] + k] = mx, y
        mem[WY["ic_t"] + k] = ICICLE_TICKS
    mem[WY["ic_t"] + 2] = 0


def run(env, name, setup, pilot):
    """Returns (icicle strikes taken, cart ticks the hero stood on a mark
    without moving: no pad, or a pad the cart refuses). The arena ticks every other
    frame here, so a pose is compared across cart ticks (the fuse counts
    them). A strike is read off the i-frames it sets: fight_colossus_soak can
    scale the 2 HP to 0 (a carried fraction), the hit itself still lands."""
    pb, mem = env.pb, env.pb.memory
    act_three(env)
    setup(env)
    rpc.reset_pilot()
    mem[HP], mem[IFRAMES] = 10, 0
    b = boss(mem)
    plant(mem)
    still = struck = 0
    last, fuse, clear = None, None, False
    for n in range(ICICLE_TICKS + 4):
        mem[HP], mem[IFRAMES] = 10, 0
        # A level banked, as late in the fight: the pilot's MAX beat (Up +
        # A at the head) outranked the step off and held the hero there.
        mem[WILL] = 1
        hold(env, name)
        mem[b + 14] = max(mem[b + 14], mem[b + 23] // 4 + 8)   # stays Act III
        obs = env.observe()
        action = rpc.controller_action(obs, n) if pilot else 0
        if pilot:
            marks = [(mem[WY["ic_x"] + k], mem[WY["ic_y"] + k]) for k in range(3)
                     if mem[WY["ic_t"] + k]]
            cx, cy = obs["x"] + 8, obs["y"] + 12
            on = any(abs(cx - mx) < rpc.WYRM_ICICLE_HIT and abs(cy - my) < rpc.WYRM_ICICLE_HIT
                     for mx, my in marks)
            here, now = (obs["x"], obs["y"]), mem[WY["ic_t"]]
            clear |= not on
            if now != fuse:                  # a cart tick since the last
                # Once clear it goes back and forth over the edge to shoot at
                # the head; whether that reads as standing is the tick phase.
                still += on and here == last and not clear
                last, fuse = here, now
        env._set_action(action)
        falling = any(mem[WY["ic_t"] + k] == 1 for k in range(3))
        pb.tick()
        struck += falling and (mem[IFRAMES] > 0 or mem[HP] < 10)
        if not any(mem[WY["ic_t"] + k] for k in range(3)):
            break
    env._set_action(0)
    return struck, still


def lua_bot_step(sunk, wall_south=False):
    """wyrm_combat_keys's step under lupa: the hero at HERO on the two
    aimed marks, the body at the eyes (standing unless `sunk`); with
    `wall_south` no pose below the hero's is walkable."""
    from lupa import LuaRuntime
    bot = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
    lua = LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    ram = {}
    g.read8 = lambda a: ram.get(int(a), 0)
    lua.execute("emu = { read8 = function(_, a) return read8(a) end }")
    for k, v in (("KEY_A", 1), ("KEY_RIGHT", 0x10), ("KEY_LEFT", 0x20),
                 ("KEY_UP", 0x40), ("KEY_DOWN", 0x80)):
        g[k] = v
    g.QUINTRA_ARENA_W, g.QUINTRA_ARENA_H = 224, 136
    g.SOUTH_WALL = HERO[1] + 1 if wall_south else 999
    lua.execute("function pixel_feet_blocked(x, y) return y >= SOUTH_WALL and 1 or 0 end\n"
                "function pixel_body_obstacles() return 0 end")
    a = bot.index("WYRM_MARK_STEPS = {")
    lua.execute(bot[a:bot.index("function target_wyrm_live()", a)])
    for i, name in enumerate(("WY_SUNK", "WY_TX", "WY_TY", "WY_IC_T", "WY_IC_X", "WY_IC_Y")):
        g[name] = 0x100 * (i + 1)
    ram[0x100] = int(sunk)
    ram[0x200], ram[0x300] = (EYES[0] - 29) >> 3, (EYES[1] - 28) >> 3
    for k, (mx, my) in enumerate(SOAK_MARKS):
        ram[0x400 + k], ram[0x500 + k], ram[0x600 + k] = ICICLE_TICKS, mx, my
    return int(g.wyrm_mark_step(*HERO))


def main():
    bot = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
    on_mark = bot[bot.index("function wyrm_combat_keys"):]
    on_mark = on_mark[:on_mark.index("\n    end\n")]
    check("return wyrm_mark_step(px, py)" in on_mark,
          "Lua bot: wyrm_combat_keys steps off a mark with wyrm_mark_step")
    rpc_src = (ROOT / "scripts/run_pyboy_checkpoints.py").read_text()
    check(re.search(r"lambda x, y: \(pose_open\(obs, x, y, False\)\s*"
                    r"and pose_open\(obs, x, y\)\)", rpc_src) is not None,
          "pilot: wyrm_action gets the cart's step test (statue box included)")
    for sunk in (False, True):
        key = lua_bot_step(sunk)
        check(key == 0x80, f"Lua bot, {'submerged' if sunk else 'stuck head'}: "
                           f"steps Down off the marks ({key:#x})")
    key = lua_bot_step(False, wall_south=True)
    check(key != 0 and not key & 0x40 and not key & 0x80,
          f"Lua bot, stuck head, a wall south: a step to the side, never Up "
          f"into the body ({key:#x})")
    # make builds tmp/stage-states; a missing checkpoint is a failure, not
    # a quiet pass.
    assert STATE.exists(), f"no stage state {STATE} (run make)"
    global pose, eyes
    env = QuintraPyBoyEnv(ROM)
    for name, setup, at, eyes in (
            ("stuck head", stuck, HERO, EYES), ("submerged", submerged, HERO, EYES),
            ("submerged, south wall", submerged, SOUTH, EYES),
            ("stuck head, south wall", stuck, SOUTH, EYES_LOW)):
        pose = at
        struck, _ = run(env, name, setup, pilot=False)
        check(struck > 0, f"{name}: control, a hero standing there is struck")
        struck, still = run(env, name, setup, pilot=True)
        check(struck == 0, f"{name}: the pilot steps off the marks (struck {struck})")
        check(still <= REACT_TICKS,
              f"{name}: never still on a mark past its first tick ({still} ticks)")
    # ROM-free, the soak's pose and marks.
    act = rpc.wyrm_mark_step(SOAK_MARKS, *HERO)
    check(act == rpc.ACTION_DOWN,
          f"Down, 10 px off the marks, clears the cart's 8 px hit box ({act:#x})")
    body_north = lambda x, y: y >= HERO[1]                  # noqa: E731
    act = rpc.wyrm_mark_step(SOAK_MARKS, *HERO, body_north)
    check(act == rpc.ACTION_DOWN, f"the body north: Down ({act:#x})")
    boxed = lambda x, y: y == HERO[1]                       # noqa: E731
    act = rpc.wyrm_mark_step(SOAK_MARKS, *HERO, boxed)
    check(act in (rpc.ACTION_LEFT, rpc.ACTION_RIGHT),
          f"a wall south, the body north: a step to the side ({act:#x})")
    print(f"test_pilot_wyrm_icicles: {'PASS' if not failures else 'FAIL'} ({failures} failure(s))")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
