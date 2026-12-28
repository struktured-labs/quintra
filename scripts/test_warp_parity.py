#!/usr/bin/env python3
"""The rift plan (#1926) in the cartridge is the reference's, seed by seed.

An Index run into each of stages 3 to 6, over SEEDS seeds a stage: the rift, the
way back, the three hints, both targets and the turn from warp_plan.c equal
warp.rs's. The dungeon's own graph and Law Lock are as they are without the
plan, whichever other dungeon it had to survey; and it is on by default.

    uv run --with pyboy python scripts/test_warp_parity.py
"""
import io
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_title_stage_warp import CLASS_SELECT, ROOM, SCREEN, boot, enter_index, press, symbol, ticks, until  # noqa: E402

os.environ["QUINTRA_RIFTS"] = "1"      # as the cart ships them (the shim turns them off)
ROOT = Path(__file__).resolve().parent.parent
RS, ON, ZONE = symbol("run_state"), symbol("warp_zones_on"), symbol("warp_zone")
CLOCK = symbol("loop_frame_counter")
SEEDS = int(os.environ.get("QUINTRA_WARP_SEEDS", "24"))


def own(pb):
    """The dungeon's graph and Law Lock, as the rooms read them."""
    m = pb.memory
    f = lambda name, n: tuple(m[symbol(name) + i] for i in range(n))
    n = m[symbol("ll_gate_n")]
    a = m[symbol("ll_altar_n")]
    return (tuple(m[RS + i] for i in range(35, 60)), m[RS + 11], n, a, f("ll_gate_a", n), f("ll_gate_b", n),
            f("ll_altar", a), f("ll_role", 7), m[symbol("ll_bb")], m[RS + 1])


def begin(pb, state, clock, on):
    pb.load_state(io.BytesIO(state))
    m = pb.memory
    pb.button_press("a")
    for t in range(60):
        if m[SCREEN] == CLASS_SELECT:
            m[CLOCK], m[CLOCK + 1] = clock & 255, clock >> 8
        m[ON] = on
        pb.tick()
        if m[SCREEN] != CLASS_SELECT:
            break
    pb.button_release("a")
    ticks(pb, 40)
    pb.button_press("a")                    # the gear page; it may still be planning
    n = seen = 0
    for _ in range(1500):                   # black, until the room shows
        pb.tick()
        veil = m[symbol("palette_veil")]
        if m[SCREEN] == ROOM and seen and not veil:
            break
        seen |= veil
        n += veil != 0
    else:
        raise AssertionError("no room")
    pb.button_release("a")
    ticks(pb, 2)
    return n


def main():
    pb = boot()
    assert pb.memory[ON] == 1, "the cart ships without its rifts"
    pb.stop(save=False)
    checked = held = back = 0
    slow, waits = 0, []
    for stage in (2, 3, 4, 5):
        pb = boot()
        enter_index(pb)
        for _ in range(stage):
            press(pb, "right", 8)
        press(pb, "a", 20)
        until(pb, CLASS_SELECT)
        ticks(pb, 40)
        out = io.BytesIO()
        pb.save_state(out)
        got = {}
        for k in range(SEEDS):
            clock = (k * 2657 + stage * 977 + 5) & 0xFFFF
            n0 = begin(pb, out.getvalue(), clock, 0)
            plain = own(pb)
            n1 = begin(pb, out.getvalue(), clock, 1)
            assert own(pb) == plain, f"stage {stage + 1}, clock {clock}: the plan changed the dungeon"
            slow = max(slow, n1 - n0)
            waits.append(n1 - n0)
            m = pb.memory
            seed = int.from_bytes(bytes(m[RS + 2 + i] for i in range(4)), "little")
            got[seed] = tuple(m[ZONE + i] for i in range(8))
        pb.stop(save=False)
        ref = subprocess.run(["cargo", "run", "-q", "--release", "-p", "quintra-procgen", "--bin", "warp-dump", "--",
                              *(f"{s:08X}" for s in got)], cwd=ROOT / "tools", check=True, capture_output=True, text=True).stdout
        for line in ref.splitlines():
            seed, *ways = line.split("|")
            want = None
            for w in ways:
                if w != "-":
                    bb, cell, hints, target, bk, bt, cw = w.split()
                    if int(bb) == stage:
                        want = (int(cell), int(bk), *map(int, hints.split(",")), int(target), int(bt), int(cw))
            have = got[int(seed, 16)]
            checked += 1
            if want is None:
                assert have[0] == 255 and have[1] == 255, f"{seed} stage {stage + 1}: a rift the reference has not: {have}"
                continue
            held += 1
            back += want[1] != 255
            if want[1] == 255:
                want, have = want[:6] + want[7:], have[:6] + have[7:]
            assert have == want, f"{seed} stage {stage + 1}: cart {have}, reference {want}"
    assert held and back
    assert slow < 10, f"{slow} frames more at the door: a player would notice"
    print(f"[warp-parity] PASS {checked} dungeons, {held} with a rift ahead, {back} with the way back: cart == "
          f"reference; the dungeon itself unchanged; the door never slower for it (middle {sorted(waits)[len(waits) // 2]:+d} black frames, worst {slow:+d}); on by default")


if __name__ == "__main__":
    main()
