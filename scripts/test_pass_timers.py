#!/usr/bin/env python3
"""ROM contract (#1361): the weapon surge and the transform count game-logic
passes, not frames.

Both timers tick 8 times every 60 passes that reach room_tick's weapons
block: at one frame a pass that is today's 7.5-frame tick, so the content's
durations hold (Grand Surge 160 = 20 s; the Pack screen's x8/60 seconds).
They used to tick on the run clock's frame fraction, so a pass that took 2
frames ran them twice as fast per pass, and a pass-keyed replay split when
only the frame cost changed (#1355, pass 302 of test_pilot_room201).

The test lies to the run clock: at each room_tick entry it writes
g_vbl_ticks = 1, then 2 (one or two frames since the last pass). It counts
passes that reach the countdown (magic_input runs just before it on every
such pass) and requires 80 ticks of each timer in 600 passes both times.
"""
import re
from pathlib import Path

from test_surge import boot_class

ROOT = Path(__file__).resolve().parent.parent
NOI = (ROOT / "rom/working/quintra.noi").read_text()
PASSES = 600                       # ten whole 60-pass cycles: phase-free
TICKS = PASSES * 8 // 60           # 80
START = 250


def addr(name):
    m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not m:
        raise RuntimeError(f"missing symbol {name}")
    return int(m.group(1), 16)


SCREEN = addr("_loop_current_screen")
PLAYER = addr("_player")
ENTITIES = addr("_entities")
VBL = addr("_g_vbl_ticks")
SURGE = addr("_room_weapon_surge_ticks")
TRANSFORM = addr("_room_transform_ticks")


def hook(pb, name, fn, ctx):
    a = addr(name)
    pb.hook_register(a >> 16, a & 0xFFFF, fn, ctx)


def run(frames_a_pass):
    pb = boot_class(1, SCREEN, PLAYER)          # Sauran: no blade, no stab
    ctx = {"passes": 0, "frames": frames_a_pass, "on": False}

    def at_tick(c):
        if c["on"]:
            pb.memory[VBL] = c["frames"]

    def at_block(c):
        if c["on"]:
            c["passes"] += 1

    hook(pb, "_room_tick", at_tick, ctx)
    hook(pb, "_magic_input", at_block, ctx)
    for i in range(32 * 28):
        pb.memory[ENTITIES + i] = 0
    pb.tick()
    pb.memory[SURGE] = START
    pb.memory[TRANSFORM] = START
    ctx["on"] = True
    guard = 0
    while ctx["passes"] < PASSES:
        pb.memory[PLAYER + 15] = 255             # i-frames: nothing interrupts
        for i in range(32 * 28):                 # an empty room: no hit-stop
            pb.memory[ENTITIES + i] = 0
        pb.tick()
        guard += 1
        assert guard < PASSES * 3, f"only {ctx['passes']} passes in {guard} frames"
    ctx["on"] = False
    got = (START - pb.memory[SURGE], START - pb.memory[TRANSFORM], ctx["passes"])
    pb.stop(save=False)
    return got


def main():
    one = run(1)
    two = run(2)
    for frames, (surge, transform, passes) in ((1, one), (2, two)):
        assert passes == PASSES, f"{passes} passes counted, wanted {PASSES}"
        assert surge == TICKS, (
            f"at {frames} frame(s) a pass the surge ticked {surge} times in "
            f"{PASSES} passes, wanted {TICKS}: it must count passes, not frames")
        assert transform == TICKS, (
            f"at {frames} frame(s) a pass the transform ticked {transform} "
            f"times in {PASSES} passes, wanted {TICKS}")
    print(f"[pass-timers] PASS surge and transform tick {TICKS} times in "
          f"{PASSES} passes at 1 and at 2 frames a pass")


if __name__ == "__main__":
    main()
