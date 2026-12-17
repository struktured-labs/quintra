#!/usr/bin/env python3
"""Hexa Dragmar behaviour trace, for proving a refactor changes nothing (#1301).

Records a scripted sanctum fight, one row per GAME frame: the hero, HP, RNG,
every Hexa state byte, the core, the camera and shadow OAM. Recording starts
at the first room_draw where the spotlight timer reads 80, and input is set
inside the game's own input_poll (a hook on the `ld (_input_keys), a` after
`call _joypad` replaces A), so lag cannot move a press to another game
frame and two ROMs that behave alike give identical rows.

  record:  hexa_trace.py <tree root> <out.json> [frames] [start HP] [focus]
           runs <tree root>'s ROM and scripts; `focus` parks the hero under
           the top limb firing up (it breaks limbs), else it strafes
  compare: hexa_trace.py --compare <a.json> <b.json>

  uv run --with pyboy --with pillow --with numpy python scripts/hexa_trace.py ...
"""
import json, sys
from pathlib import Path

if sys.argv[1] == "--compare":
    A = json.load(open(sys.argv[2])); B = json.load(open(sys.argv[3]))
    first = None
    n = 0
    for f, (a, b) in enumerate(zip(A, B)):
        d = [k for k in a if a[k] != b[k]]
        if d:
            n += 1
            first = first if first is not None else (f, d)
    print(f"frames {min(len(A), len(B))}, differing {n}, first {first}")
    sys.exit(1 if n or len(A) != len(B) else 0)

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root / "scripts"))
import test_hexa_dragmar as th  # noqa: E402

N = int(sys.argv[3]) if len(sys.argv) > 3 else 1500
START_HP = int(sys.argv[4]) if len(sys.argv) > 4 else 0
pb = th.qualified_sanctum()
noi = th.NOI
def a(n): return th.addr(n)
rd = a("_room_draw")
syms = {k: a(k) for k in ("_rng_state", "_hexa_spotlight_limb", "_hexa_spotlight_timer",
                          "_hexa_phase", "_hexa_limb_state", "_hexa_limb_timer",
                          "_hexa_limb_flash", "_hexa_limb_ox", "_hexa_limb_oy",
                          "_hexa_mark_x", "_hexa_mark_y", "_room_camera_x", "_room_camera_y",
                          "_hexa_core_entity")}
m = pb.memory
rows, frame, errs = [], [0], []
# A fixed dance: strafe under the limbs and fire, periodically dodge.
PLAN = ["left", "right", "up", "down"]
armed = [False]
def snap(_):
    if not armed[0]:
        if m[syms["_hexa_spotlight_timer"]] != 80:
            return
        armed[0] = True
        if START_HP:
            m[th.EN + m[syms["_hexa_core_entity"]] * th.ENTITY + 14] = START_HP
    f = frame[0]; frame[0] += 1
    core = m[syms["_hexa_core_entity"]]
    e = th.EN + core * th.ENTITY
    rows.append({
        "hero": [m[th.PL + k] for k in (1, 2, 9, 10, 11, 12, 15)],
        "rng": [m[syms["_rng_state"] + k] for k in range(4)],
        "hexa": [m[syms["_hexa_spotlight_limb"]], m[syms["_hexa_spotlight_timer"]], m[syms["_hexa_phase"]],
                 m[syms["_hexa_mark_x"]], m[syms["_hexa_mark_y"]]]
                + [m[syms[n] + i] for n in ("_hexa_limb_state", "_hexa_limb_timer", "_hexa_limb_flash",
                                            "_hexa_limb_ox", "_hexa_limb_oy") for i in range(5)],
        "core": [m[e + k] for k in (0, 1, 3, 7, 14)],
        "cam": [m[syms["_room_camera_x"]], m[syms["_room_camera_y"]]],
        "oam": [m[SHADOW + k] for k in range(160)],
        "ents": sum((m[th.EN + i * th.ENTITY + 1] & 1) for i in range(32)),
    })
    try:
        drive(f + 1)
    except Exception as ex:  # PyBoy hooks swallow exceptions
        errs.append(repr(ex))


# Input is set in the game's own poll, once per game frame: a hook on the
# `ld (_input_keys), a` after `call _joypad` in input_poll replaces A, so a
# lag frame cannot move a press to another game frame. (PyBoy button events
# raised inside a hook never reach the game.)
KEY = {"right": 0x01, "left": 0x02, "up": 0x04, "down": 0x08, "a": 0x10}
poll_n = [0]
FOCUS = len(sys.argv) > 5 and sys.argv[5] == "focus"
def keys_for(f):
    if FOCUS:   # face up under the top limb, then fire straight up
        return (KEY["up"] if f < 6 else 0) | (KEY["a"] if f % 6 < 3 else 0)
    k = KEY[PLAN[(f // 40) % 4]]
    if f % 6 < 3: k |= KEY["a"]
    return k
def on_poll(_):
    if not armed[0]:
        return
    pb.register_file.A = keys_for(poll_n[0])
    poll_n[0] += 1
def drive(f):
    m[th.PL + 2] = m[th.PL + 1] or 8
SHADOW = a("_shadow_OAM")
ip = a("_input_poll") & 0xFFFF
ib = bytes(m[ip + k] for k in range(24))
call_at = ib.index(0xCD)                     # call _joypad
assert ib[call_at + 3] == 0xEA, ib.hex()     # ld (_input_keys), a
pb.hook_register(0, ip + call_at + 3, on_poll, None)
bank, addr = rd >> 16, rd & 0xFFFF
pb.hook_register(bank, addr, snap, None)
while not armed[0]:
    pb.tick()
ticks = 0
while frame[0] < N:
    pb.tick()
    ticks += 1
pb.hook_deregister(bank, addr)
json.dump(rows[:N], open(sys.argv[2], "w"))
print("errs", errs[:2], len(errs)); print("ticks", ticks, "frames", len(rows), "boss hp end", rows[N - 1]["core"][4], "phase", rows[N - 1]["hexa"][2])
