#!/usr/bin/env python3
"""Two balance-bot targeting rules that kept the Picsean stage-9 contracts green.

* An immortal Bubble (ENEMY_BUBBLE with ai_data[2] == ENEMY_AUX_BUBBLE_IMMORTAL,
  entity.h) is no target: it rejects every hit and never holds a room's
  clear. With #903's knockback clamp, Picsean chased one for 4,400 frames in
  a Void Sanctum room and was chipped to death (the PyBoy pilot skips it
  too, #902).
* A Stage Reaper asleep off camera in a streamed court has no cast to time:
  its wind-up does not count down while it sleeps, and backing away from
  the "pending" cast kept it asleep. Picsean bobbed at the south edge of
  room 201 for 58,000 frames (main after #897).

This runs the bot's own enemy_target and reaper_release_in under lupa with
a stub `emu` over a fake 32-slot entity table (28-byte entries, as entity.c).
test_final_sigil_controller.sh and test_picsean_victory_replay.sh are the
live mGBA contracts.
"""
from __future__ import annotations

from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
EN = 0xC100
BUBBLE, REAPER, IMMORTAL = 44, 34, 0xB7
ONSCREEN = 0x05  # active (bit 0) + on screen (bit 2)


def bot(arena_w=160, arena_h=136):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(f"""
        pymem = {{}}
        EN = {EN}
        QUINTRA_ARENA_W, QUINTRA_ARENA_H = {arena_w}, {arena_h}
        enemy_seen, enemy_mask, unreachable_targets = {{}}, 0, {{}}
        emu = {{}}
        function emu:read8(a) local v = pymem[a]; if v == nil then return 0 end; return v end
    """)
    for name in ("function enemy_target(", "function reaper_release_in("):
        a = BOT.index(name)
        b = BOT.index("\nend\n", a) + 5
        start = BOT.rfind("\n\n", 0, a)  # include the constants above it
        lua.execute(BOT[start:b])
    return lua, lua.globals().pymem


def put(mem, slot, kind, x, y, aux2=0, aux3=0, flags=ONSCREEN):
    p = EN + slot * 28
    mem[p], mem[p + 1] = 2, flags
    mem[p + 3], mem[p + 7] = x, y
    mem[p + 14] = 9
    mem[p + 17], mem[p + 19], mem[p + 20] = kind, aux2, aux3


def test_immortal_bubble_is_no_target():
    lua, mem = bot()
    put(mem, 0, BUBBLE, 70, 60, aux2=IMMORTAL)   # nearest, immortal
    put(mem, 1, 11, 120, 100)                     # a killable body
    t = lua.globals().enemy_target(60, 60)
    assert t is not None and t.kind == 11, (
        f"targets kind {t and t.kind}: the immortal Bubble is not a fight")
    for k in list(mem.keys()):
        mem[k] = None
    put(mem, 0, BUBBLE, 70, 60, aux2=IMMORTAL)
    assert lua.globals().enemy_target(60, 60) is None, "only an immortal Bubble left"


def test_ordinary_bubble_is_still_a_target():
    lua, mem = bot()
    put(mem, 0, BUBBLE, 70, 60, aux2=0)
    t = lua.globals().enemy_target(60, 60)
    assert t is not None and t.kind == BUBBLE, "a mortal Bubble must stay a target"


def test_reaper_cast_is_timed_only_awake():
    # Streamed court (taller than a screen): off camera means asleep.
    lua, mem = bot(arena_h=240)
    put(mem, 0, REAPER, 136, 8, aux2=1, aux3=12, flags=0x01)  # off camera
    g = lua.globals()
    t = g.enemy_target(138, 150)
    assert t is not None and t.kind == REAPER and t.asleep, "the sleeper is still the target"
    assert g.reaper_release_in(t) is None, "timed a frozen wind-up on a sleeping Reaper"
    mem[EN + 1] = ONSCREEN
    t = g.enemy_target(138, 40)
    assert not t.asleep and g.reaper_release_in(t) == 12, "an awake wind-up must be timed"


def main() -> int:
    tests = [test_immortal_bubble_is_no_target, test_ordinary_bubble_is_still_a_target,
             test_reaper_cast_is_timed_only_awake]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"[bot-bubble-reaper] PASS {len(tests)} checks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
