#!/usr/bin/env python3
"""Wolfkin full-Will MAX: the dive turns round and the whirlwind never stalls.

#543 Sword Dive: out facing the aim with the blade leading; at the turn he
faces the other way and the blade turns to lead him home; landing gives back
the facing he cast with. Held d-pad input cannot override either leg.

#544 Whirlwind: one continuous turn. Every frame has all four pieces up and
cutting (the trailing arc never blanks, including past the old 256-frame age
wrap), the heading only ever steps one 45-degree notch forward, no heading
is held 4 frames unless a room-loop pass overran, the turn keeps real time (about 2 video frames a
heading), and cuts in a crowd never freeze the world (hit-stop stays 0).
The body turns with the blade through all four walk views, clockwise a
quarter at a time, and releasing A gives back the cast facing.
"""
import re

from test_will_max import PLAYER, boot
from test_wolfkin_max_dive_spin import (
    BACK, OUT, SPIN, MODE, ROOT, addr, arm, blade, cast, crawler, pos,
)

FACING = PLAYER + 13
IFRAMES = PLAYER + 15
FACE_E, FACE_W = 1, 3
HITSTOP = addr("_g_hitstop")
HOLD = addr("_room_continue_hold")
LOOP_COUNT = addr("_loop_frame_counter")   # +1 per room-loop pass
SWORD_BASE = int(re.search(r"#define SPR_SWORD_BASE\s+(\d+)",
                           (ROOT / "src/game/wolfkin_sword.h").read_text()).group(1))
CLAW_BLANK = SWORD_BASE + 13
SPIN_FRAMES = 400            # past one 256-update age wrap of the old blade


def check(label, cond, detail=""):
    if not cond:
        raise AssertionError(f"{label}: {detail}")
    print(f"  ok  {label}")


def blade_dirs(pb):
    return sorted({pb.memory[e + 24] & 7 for e in blade(pb)})


# Facing as of the start of each game frame. Held d-pad movement writes
# player.facing and the dive puts it back later in the same frame, so a
# PyBoy tick boundary between the two writes would read a facing no frame
# ever ends with (layout-sensitive, as in #517). input_poll runs first in
# every frame, after the previous frame has settled.
INPUT_POLL = addr("_input_poll")
FRAME_START = {"facing": None}


def _frame_start(pb):
    FRAME_START["facing"] = pb.memory[FACING]


def hook_frame_start(pb):
    pb.hook_register(INPUT_POLL >> 16, INPUT_POLL & 0xFFFF, _frame_start, pb)


def run_dive(pb, pads, hold_pad):
    """Cast a dive with `pads` held; optionally keep holding them home.
    Returns per-frame (mode, facing, blade headings) and the landing facing."""
    arm(pb)
    for p in pads:
        pb.button_press(p)
    pb.button_press("a")
    frames = []
    for _ in range(200):
        FRAME_START["facing"] = None
        pb.tick()
        mode = pb.memory[MODE]
        if mode in (OUT, BACK):
            facing = FRAME_START["facing"]
            if facing is None:
                facing = pb.memory[FACING]
            frames.append((mode, facing, blade_dirs(pb)))
            pb.button_release("a")
            if not hold_pad:
                for p in pads:
                    pb.button_release(p)
        elif frames:
            break
    for p in pads:
        pb.button_release(p)
    pb.button_release("a")
    landed = pb.memory[FACING]
    return frames, landed, pb.memory[MODE]


def dive_tests(pb):
    for pads, hold_pad, aim in ((("right",), False, 2),
                                (("right",), True, 2),
                                (("up", "right"), False, 1)):
        tag = f"dive {'+'.join(pads)}{' held' if hold_pad else ''}"
        frames, landed, mode = run_dive(pb, pads, hold_pad)
        out = [f for f in frames if f[0] == OUT]
        back = [f for f in frames if f[0] == BACK]
        check(f"{tag}: flies out and home", out and len(back) > 4 and mode == 0,
              f"out={len(out)} back={len(back)} mode={mode}")
        cast_face = out[0][1]
        if aim == 2:
            check(f"{tag}: faces east going out", cast_face == FACE_E,
                  f"facing={cast_face}")
        check(f"{tag}: keeps the cast facing all the way out",
              all(f[1] == cast_face for f in out), f"{[f[1] for f in out]}")
        check(f"{tag}: blade leads the way out",
              all(f[2] in ([aim], []) for f in out), f"{[f[2] for f in out]}")
        home = (cast_face + 2) & 3
        # The turn frame itself may be sampled mid-tick.
        check(f"{tag}: turns round for the return leg",
              all(f[1] == home for f in back[1:]),
              f"want {home}, got {[f[1] for f in back]}")
        rev = (aim + 4) & 7
        check(f"{tag}: blade turns to lead him home",
              all(f[2] in ([rev], []) for f in back[1:]) and any(f[2] for f in back),
              f"want [{rev}], got {[f[2] for f in back]}")
        check(f"{tag}: landing restores the cast facing", landed == cast_face,
              f"landed facing {landed}, cast {cast_face}")


def heading(pb, e):
    age = pb.memory[e + 17]
    return ((pb.memory[e + 24] & 7) + (((age - 1) & 15) >> 1)) & 7


def spin_tests(pb):
    arm(pb, x=72)
    x0, y0 = pos(pb)
    ring = [crawler(pb, 8 + k, x0 + dx, y0 + dy)
            for k, (dx, dy) in enumerate(((22, 4), (-22, 4), (4, 22), (4, -22)))]
    cast(pb, None)                       # A stays held
    check("spin: running", pb.memory[MODE] == SPIN, f"mode={pb.memory[MODE]}")
    hp0 = [pb.memory[e + 14] for e in ring]
    heads, bad, hitstop, blank, torn = [], [], [], [], 0
    faces, loops = [], []
    for f in range(SPIN_FRAMES):
        pb.memory[HOLD] = 200            # bodies stay put in the ring
        # The whirlwind grants no i-frames, and a hurt hero rightly staggers
        # (combat.c hit-stop). Keep him unhurt so only the spin is measured.
        pb.memory[IFRAMES] = 200
        pb.tick()
        if pb.memory[MODE] != SPIN:
            raise AssertionError(f"spin ended early at frame {f}")
        faces.append(pb.memory[FACING])
        loops.append(pb.memory[LOOP_COUNT])
        pieces = blade(pb)
        if len(pieces) != 4:
            bad.append((f, len(pieces)))
            continue
        if pb.memory[HITSTOP]:
            hitstop.append(f)
        if any(pb.memory[e + 12] == CLAW_BLANK for e in pieces):
            blank.append(f)
        hs = {heading(pb, e) for e in pieces}
        if len(hs) > 1:
            torn += 1                    # sampled mid-update
            continue
        heads.append((f, hs.pop()))
    pb.button_release("a")
    pb.tick(4)
    end_facing = pb.memory[FACING]
    cuts = sum(h0 - pb.memory[e + 14] for h0, e in zip(hp0, ring))
    check("spin: four pieces every frame", not bad, f"{bad[:10]}")
    check("spin: the arc never blanks", not blank, f"frames {blank[:10]}")
    check("spin: every heading sampled", torn <= SPIN_FRAMES // 50,
          f"{torn} torn samples")
    steps = [((b - a) & 7, fb) for (fa, a), (fb, b) in zip(heads, heads[1:])
             if fb == fa + 1]
    check("spin: only ever one notch forward",
          all(d in (0, 1) for d, _ in steps),
          f"{[s for s in steps if s[0] not in (0, 1)][:10]}")
    holds, run = [], 1
    for (fa, a), (fb, b) in zip(heads, heads[1:]):
        if b == a and fb == fa + 1:
            run += 1
        else:
            holds.append(run)
            run = 1
    inner = holds[1:]                    # the first is cut by the sampling start
    # Room-loop pass lengths in video frames, read off the loop counter.
    passes, last = [], None
    for f in range(1, len(loops)):
        if loops[f] != loops[f - 1]:
            if last is not None:
                passes.append(f - last)
            last = f
    overruns = sum(1 for p in passes if p > 2)
    # The screen only changes once per room-loop pass. In a crowd a pass
    # takes 1-2 frames and now and then 3 (an overrun); catching up after a
    # 3-frame pass would mean skipping a heading (a gap in the cut), so one
    # 4-frame hold is the floor there. Before #544, hit-stop on every cut
    # held headings 4-8 frames all the time.
    check("spin: no loop pass takes more than 3 frames", max(passes) <= 3,
          f"pass lengths {sorted(passes)[-8:]}")
    # 1 in 18: main 0540f814 measured 9 of 236 (the old 1-in-25 bound sat
    # exactly at the line), and #760's HUD sprite-band interrupt, which waits
    # out line 135 to HBlank every frame, adds three: 12 of 234.
    check("spin: a 3-frame loop pass is rare (a perf regression otherwise)",
          overruns * 18 <= len(passes), f"{overruns} of {len(passes)} passes")
    check("spin: no heading held more than 4 frames", max(inner) <= 4,
          f"longest {max(inner)} frames; holds {sorted(inner)[-8:]}")
    slow = sum(1 for h in inner if h > 3)
    # #555: the spin clock is stamped at the start of each loop pass, so a
    # 4-frame hold only follows a real overrun. Before, the stamp was taken
    # wherever in the pass the hero updated, and that jitter alone held
    # 1-4% of headings 4 frames with every pass at 1-2 frames.
    check("spin: a 4-frame hold only comes with a loop overrun",
          slow <= overruns,
          f"{slow} headings held 4 frames, {overruns} passes over 2 frames")
    mean = sum(inner) / len(inner)
    check("spin: keeps real time (~2 frames a heading)", 1.8 <= mean <= 2.25,
          f"{mean:.2f} frames a heading")
    check("spin: the crowd is being cut", cuts > 0, f"hp lost {cuts}")
    # #544 playtest: the body turns with the blade (S, E, N, W = 0..3; the
    # clockwise order is N E S W), one quarter at a time, and the cast
    # facing (east) comes back when A is released.
    clockwise = {2: 1, 1: 0, 0: 3, 3: 2}
    turns = [(a, b) for a, b in zip(faces, faces[1:]) if a != b]
    check("spin: the body faces all four ways", set(faces) == {0, 1, 2, 3},
          f"facings seen {sorted(set(faces))}")
    check("spin: the body turns clockwise a quarter at a time",
          all(clockwise[a] == b for a, b in turns),
          f"{[t for t in turns if clockwise[t[0]] != t[1]][:6]}")
    check("spin: the body turns once a revolution per quarter",
          len(turns) >= 4 * (SPIN_FRAMES // 16) - 4, f"{len(turns)} turns")
    check("spin: release gives back the cast facing", end_facing == FACE_E,
          f"facing {end_facing}")
    check("spin: cuts never freeze the world", not hitstop,
          f"hit-stop on frames {hitstop[:10]}")


def main():
    pb = boot(0)
    hook_frame_start(pb)
    try:
        dive_tests(pb)
        spin_tests(pb)
    finally:
        pb.stop(save=False)
    print("[wolfkin-max-continuity] PASS dive turns round and restores its "
          "facing; whirlwind continuous, real-time, no hit-stop, arc steady")


if __name__ == "__main__":
    main()
