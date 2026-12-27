#!/usr/bin/env python3
"""The pilot waits beside Rimeweaver's jaws, not under them (#1823).

Rimeweaver rears for WY_REAR_TICKS and then lunges down his own column. Only
the head's 32 columns bite. The pilot waited right under the head and left it
on the first frame of the tell, which no person can do: with a human reaction
time the average tier fell from 24 wins of 80 to 3, and from beside the jaws it
won 30.

Pure Python, no ROM: wyrm_action moves a hero one pixel a frame, with the
bite's columns, the posts and the tell read from frost_wyrm.c and .h.

  * between moves the hero comes to rest off the jaws, at every post, from
    wherever they start;
  * a hero who sees the rear-up late, at each tier's reaction time, is never in
    the jaws' columns while he lunges;
  * they walk on out from under the coils where there is floor for it;
  * control: a hero who waits under the head and reacts late is bitten.

usage: PYTHONPATH=scripts uv run --with pyboy python scripts/test_pilot_wyrm_stance.py
"""
import re
from pathlib import Path

from balance_arena import PROFILES
from run_pyboy_checkpoints import ACTION_LEFT, ACTION_RIGHT, wyrm_action

ROOT = Path(__file__).resolve().parents[1]
C = (ROOT / "src/game/frost_wyrm.c").read_text()
H = (ROOT / "src/game/frost_wyrm.h").read_text()
REAR_TICKS = int(re.search(r"#define WY_REAR_TICKS\s+(\d+)", H).group(1))
POSTS = [int(v) * 8 for v in re.search(r"post_tx\[3\] = \{([^}]*)\}", C).group(1).split(",")]
BITE = [int(v) for v in re.search(
    r"fangs = bite && !\(px \+ 13 < bx \+ (\d+) \|\| px \+ 2 >= bx \+ (\d+)", C).groups()]
WIDTH = int(re.search(r"#define WYRM_W (\d+)", H).group(1)) * 8
IDLE, REAR, LUNGE = 0, 2, 3
FLOOR = (8, 200)              # hero x the arena holds
LUNGE_FRAMES = 14             # two ticks a row, down to the hero


def in_jaws(px, bx):
    return px + 13 >= bx + BITE[0] and px + 2 < bx + BITE[1]


def step(px, bx, mode, frame):
    body = {"x": bx, "y": 8, "mode": mode, "open": False, "eyes": None, "icicles": ()}
    act = wyrm_action(body, px, 72, frame)
    px += (act == ACTION_RIGHT) - (act == ACTION_LEFT)
    return min(max(px, FLOOR[0]), FLOOR[1])


def lunge(px, bx, late, rooted=False):
    """The hero's x at the end, and whether the jaws could reach them. Until
    they react they go on waiting, or stand where they are if `rooted`."""
    bitten = False
    for t in range(REAR_TICKS + LUNGE_FRAMES):
        mode = REAR if t < REAR_TICKS else LUNGE
        if t >= late or not rooted:
            px = step(px, bx, mode if t >= late else IDLE, 640 + t)
        bitten |= t >= REAR_TICKS and in_jaws(px, bx)
    return px, bitten


def main():
    clear = 0
    for bx in POSTS:
        for start in range(FLOOR[0], FLOOR[1] + 1, 4):
            px = start
            for f in range(260):
                px = step(px, bx, IDLE, f)
                assert f < 200 or not in_jaws(px, bx), \
                    f"body at {bx}: the hero from x {start} waits in the jaws, at {px}"
            for tier, p in PROFILES.items():
                end, bitten = lunge(px, bx, p["reaction"])
                assert not bitten, f"body at {bx}, {tier}: bitten from the waiting spot {px}"
            side = -1 if px + 8 < bx + 40 else 1
            if bx - 14 >= FLOOR[0] if side < 0 else bx + WIDTH - 1 <= FLOOR[1]:
                end, _ = lunge(px, bx, PROFILES["average"]["reaction"])
                assert end + 13 < bx or end + 2 >= bx + WIDTH, \
                    f"body at {bx}: from {px} the hero stopped under the coils, at {end}"
                clear += 1
    assert clear, "no start had floor beyond the coils"
    # Control: from right under the head, a late start is a bite.
    late = PROFILES["average"]["reaction"]
    assert lunge(POSTS[1] + 32, POSTS[1], late, rooted=True)[1], "control: the head's own column is safe"
    assert not lunge(POSTS[1] + 32, POSTS[1], 0, rooted=True)[1], "control: an instant start gets clear"
    print(f"[pilot-wyrm-stance] PASS at posts {POSTS} the hero waits off the jaws and is not "
          f"bitten at a reaction of {', '.join(str(p['reaction']) for p in PROFILES.values())} "
          f"frames; {clear} starts end clear of the coils")


if __name__ == "__main__":
    main()
