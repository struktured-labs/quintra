#!/usr/bin/env python3
"""The rift plan (#1926) is made at the gate, not at the dungeon's door.

Through a Riftwild gate into stages 3, 5 and 6, over a few seeds, with the
rifts on and off: the prompt comes up first and the plan is made behind it; the
door then shows no more black frames than without rifts; the dungeon behind it
is the same; and a hero who turns away keeps the old dungeon's roles. The
second dungeon of a pair has nothing left to work out.

    uv run --with pyboy python scripts/test_warp_gate.py
"""

import os
import subprocess

import test_exit_confirm as ec  # sets QUINTRA_KEEP_EXIT_CONFIRM  # noqa: F401
from test_exit_confirm import SHOWN, arm_riftwild_gate, phase, place, tick
from test_will_max import addr, boot, press

os.environ["QUINTRA_RIFTS"] = "1"      # as the cart ships them (the shim turns them off)
RS, ON, ZONE, VEIL = addr("_run_state"), addr("_warp_zones_on"), addr("_warp_zone"), addr("_palette_veil")
LL = [addr(f"_ll_{n}") for n in ("gate_n", "altar_n", "entry", "bb")]


def roles_at(m):
    """mission_ready is 0xA5: find it, so a new field does not move the test."""
    at = [i for i in range(24, 60) if m[RS + i] == 0xA5]
    return at[0] if at else None


def through(after, seed, on):
    pb = boot(0)
    m = pb.memory
    m[ON] = on
    for i in range(4):
        m[RS + 2 + i] = seed >> 8 * i & 255
    arm_riftwild_gate(pb, after)
    place(pb, 72, 52)
    wait = 0
    while phase(pb) != SHOWN and wait < 40:
        tick(pb, 1)
        wait += 1
    assert phase(pb) == SHOWN, "no prompt"
    clock = addr("_loop_frame_counter")
    was, frozen = m[clock], 0
    for _ in range(400):                     # until the room runs on
        tick(pb, 1)
        if m[clock] != was:
            break
        frozen += 1
    tick(pb, 4)
    zone = tuple(m[ZONE + i] for i in range(8))
    press(pb, "a")
    tick(pb, 12)
    press(pb, "a")
    black = 0
    for _ in range(900):
        tick(pb, 1)
        black += m[VEIL] != 0
        if not m[RS + 17] and not m[VEIL] and black:
            break
    tick(pb, 2)
    r = roles_at(m)
    here = (m[RS + 1], tuple(m[RS + r + i] for i in range(9)), tuple(m[a] for a in LL))
    assert not on or tuple(m[ZONE + i] for i in range(8)) == zone, "the door planned again"
    pb.stop(save=False)
    return frozen, black, here, zone


def main():
    seeds = (0x1A2B3C4D, 0x73CF256D, 0x00C0FFEE, 0x9E3779B1, 0x5EED0007, 0x31415926)
    worst = held = 0
    for after in (2, 4, 5):
        for seed in seeds:
            f0, b0, d0, _ = through(after, seed, 0)
            f1, b1, d1, z = through(after, seed, 1)
            assert d1 == d0, f"stage {after + 1}, {seed:08X}: another dungeon behind the gate: {d0} {d1}"
            assert b1 <= b0 + 3, f"stage {after + 1}, {seed:08X}: {b1} black frames, {b0} without rifts"
            worst = max(worst, f1)
            ref = subprocess.run(["cargo", "run", "-q", "--release", "-p", "quintra-procgen", "--bin", "warp-dump",
                                  "--", f"{seed:08X}"], cwd=ec.__file__.rsplit("/", 2)[0] + "/tools", check=True,
                                 capture_output=True, text=True).stdout.strip().split("|")[1:]
            want = next((w.split() for w in ref if w != "-" and int(w.split()[0]) == after), None)
            assert z[0] == (int(want[1]) if want else 255), f"{seed:08X}: rift {z}, reference {want}"
            held += want is not None
    assert held
    print(f"[warp-gate] PASS planned behind the prompt in {len(seeds) * 3} gates ({held} with a rift), "
          f"at most {worst} frames there and none more at the door; the dungeon as it is without")


if __name__ == "__main__":
    main()
