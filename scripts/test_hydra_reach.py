#!/usr/bin/env python3
"""No spot in the huge Hydra's arena is out of every head's strike (#1391).

A Boss Rush pilot parked at (149, 40), right of the coil's art but inside
its 64..160 box, for 40,000+ frames: #1367's "beside the coil" test used the
box, so every strike stopped at its head's rest (y 60-76), and the coil
caught the hero's shots. Neither side lost a point. A wider sweep found the
same at the arena's sides (and most of both flanks once heads wither) and on
the floor strip y 109..112, below the deepest bite; the volleys spray down
and out from the heart and did not cover them.

Now a strike reaches the hero at any y (up to the coil's top, down to the
floor), and a hero beyond every living head's reach window draws a stretch
from the striking head. For each act's set of heads (all three; the right
two; the middle one; its rage), this pins the hero at every standable spot
on a grid, off the coil's art (hostile shots cleared, the Hydra's HP held),
and requires a head's strike (hydra_huge_contact's own box) to land and cost
HP within FRAMES.
Measured worst first strike: 318 frames. #1659 lengthens a head's cycle (a
44-frame tell and a 48-frame stuck window after each bite), so the window
is 2000 frames (he rests longer since #1909).
"""
import io

from test_boss_identity import PL, addr, enter_boss, put16
from test_huge_golem import clear_hostile_shots
from test_huge_hydra import COIL, states
from test_hydra_coil import coil_cells
from test_hydra_flanks import CLOCK, landed

FRAMES = 2000
PX, PY, PW, PH = COIL
LOWEST_Y = 112                      # the floor above the arena's south wall
XS = list(range(8, 209, 16)) + [208]
YS = list(range(4, 105, 12)) + [LOWEST_Y]
# The rush-31677 spot (#1391) and the #1367 corners.
NAMED = [(149, 40), (151, 40), (158, 31), (50, 25)]
ACTS = {0: "act I, three heads", 1: "act II, two heads",
        2: "act III, the middle head", 3: "act IV, its rage"}


CELLS = coil_cells()


def walled(x, y):
    """GOLEM_STATUE_BOX: the hero's feet in the coil's box."""
    return (x + 13 >= PX and x + 2 < PX + PW
            and y + 15 >= PY and y + 8 < PY + PH)


def on_coil(x, y):
    """hydra_huge_contact's coil test: there the coil itself hurts the hero
    (test_hydra_coil), and its i-frames would hide a head's strike."""
    return any(x + 3 < cx * 8 + 8 and x + 13 > cx * 8
               and y + 1 < cy * 8 + 8 and y + 16 > cy * 8 for cx, cy in CELLS)


def first_strike(pb, boss, hp_b, act, x, y):
    """Frames until a head's strike lands on a hero pinned at (x, y) and
    costs HP; None if none does within FRAMES."""
    act_at = addr("_boss_act")
    for frame in range(FRAMES):
        put16(pb, PL + 9, x)
        put16(pb, PL + 11, y)
        clear_hostile_shots(pb)
        pb.memory[boss + 14] = hp_b
        pb.memory[act_at] = act
        hp = pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.tick()
        if landed(pb, x, y) is not None and pb.memory[PL + 2] < hp:
            return frame
    return None


def main():
    pb, boss = enter_boss(7, keep_open=True, clock=CLOCK)
    assert pb.memory[boss + 19] == 7, "not the Hydra"
    hp_b = pb.memory[boss + 14]
    snap = io.BytesIO()
    pb.save_state(snap)
    spots = NAMED + [(x, y) for y in YS for x in XS
                     if not walled(x, y) and not on_coil(x, y)]
    assert not any(on_coil(x, y) or walled(x, y) for x, y in NAMED)
    fails = []
    for act, what in ACTS.items():
        worst, missed = (0, None), []
        for x, y in spots:
            snap.seek(0)
            pb.load_state(snap)
            frame = first_strike(pb, boss, hp_b, act, x, y)
            # One start can fall where two strikes in a row go wide (899
            # frames at (72, 52) on a build that strikes it in 131..546 from
            # any other). A spot out of reach is out of reach from all three.
            for later in (10, 25):
                if frame is not None:
                    break
                snap.seek(0)
                pb.load_state(snap)
                for _ in range(later):
                    clear_hostile_shots(pb)
                    pb.memory[PL + 2] = pb.memory[PL + 1]
                    pb.memory[boss + 14] = hp_b
                    pb.tick()
                frame = first_strike(pb, boss, hp_b, act, x, y)
            if frame is None:
                missed.append((x, y))
            elif frame > worst[0]:
                worst = (frame, (x, y))
        print(f"  {what}: {len(spots) - len(missed)}/{len(spots)} spots struck "
              f"(latest first strike {worst[0]} frames at {worst[1]}; "
              f"heads {states(pb)})")
        fails += [(act, spot) for spot in missed]
    pb.stop(save=False)
    assert not fails, f"spots no head's strike reached in {FRAMES} frames (act, (x, y)): {fails}"
    print("PASS: test_hydra_reach")


if __name__ == "__main__":
    main()
