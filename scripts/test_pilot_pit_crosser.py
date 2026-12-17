#!/usr/bin/env python3
"""#1462: the pit guards stand down for a hero the cart lets cross pits.

lane3's QA pass (#1460): normal-corvin-s5-court-seed5eed0001 held Corvin at
(48, 125) in stage-5 room 90 for about 3,000 frames with no input. Two 2x2
trap pits side by side (columns 4-7, rows 16-17) sat under the pose. The
cart does not drop Corvin there: trap_pit_fall returns first under
TRAP_HERO_CROSSES_PITS() (class 2, or a hero holding the Hook). Traced per
stage of controller_action: the route asked for LEFT (8), across the other
pit toward its target, every frame, and pit_guard turned it into 0: its
feet centre reached a pit cell within PIT_LOOKAHEAD px, and neither side
step was an open pose.

Synthetic, no ROM. The room 90 block, moved into a compact room:

  * Corvin's route step LEFT across the pits is kept (the old stall: 0);
  * a Hook holder is treated like Corvin;
  * a Wolfkin with the same step, and stepping down onto the pits from
    above, is still guarded;
  * dash_into_pit: Corvin's dash across a pit is no fall, a Wolfkin's is;
  * the Riftwild (tile 5 is atlas art) is left alone, as before.

    uv run python scripts/test_pilot_pit_crosser.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402

FAILS: list[str] = []
W, H = pilot.ROOM_W, pilot.ROOM_H
# Room 90's two pits, moved up into a compact room: columns 4-7, rows 8-9.
BLOCK = [(x, y) for x in range(4, 8) for y in (8, 9)]
POSE = (48, 61)                   # feet rows 69/76 -> row 8/9, x+2/13 -> 6/7
CORVIN, WOLFKIN = 2, 0


def check(cond: bool, msg: str) -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {msg}")
    if not cond:
        FAILS.append(msg)


def obs_at(x: int, y: int, class_id: int, owned: int = 0,
           world: bool = False) -> dict:
    tiles = [1] * (W * H)
    for cx, cy in BLOCK:
        tiles[cy * W + cx] = pilot.BGT_PIT
    return {"x": x, "y": y, "tiles": tiles, "world_mode": world,
            "class_id": class_id, "waygear_owned": owned, "hostiles": [{}]}


def main() -> int:
    pilot._move["walkable"] = pilot.WALKABLE
    DOWN = pilot.ACTION_DOWN

    print("[pit-crosser] the room 90 block")
    LEFT = pilot.ACTION_LEFT
    corvin = obs_at(*POSE, CORVIN)
    check(not pilot.pose_open(corvin, *POSE),
          "the pose over the pits is closed to the routes, as before")
    wolf = obs_at(*POSE, WOLFKIN)
    check(pilot.pit_guard(wolf, LEFT | pilot.ACTION_A) == pilot.ACTION_A,
          "for a hero who falls, the step LEFT across the pits is dropped, A kept")
    out = pilot.pit_guard(corvin, LEFT | pilot.ACTION_A)
    check(out == LEFT | pilot.ACTION_A,
          f"Corvin keeps the step LEFT (the old stall: no step) ({out:#x})")
    hook = obs_at(*POSE, WOLFKIN, owned=pilot.WAYGEAR_HOOK_BIT)
    check(pilot.pit_guard(hook, LEFT) == LEFT, "a Hook holder keeps it too")

    print("[pit-crosser] a hero who falls is still guarded")
    # Above the block, feet centre 1 px over row 8.
    above = (4 * 8 - 8 + 4, 8 * 8 - 12 - 1)
    check(pilot.pit_guard(obs_at(*above, WOLFKIN), DOWN) & 0x0F != DOWN,
          "a Wolfkin's step down onto the pits is turned")
    check(pilot.pit_guard(obs_at(*above, CORVIN), DOWN) & 0x0F == DOWN,
          "Corvin's is not")
    check(pilot.dash_into_pit(obs_at(*above, WOLFKIN), DOWN),
          "a Wolfkin's dash across the pits is a fall")
    check(not pilot.dash_into_pit(obs_at(*above, CORVIN), DOWN),
          "Corvin's is not")

    print("[pit-crosser] the Riftwild is left alone")
    check(pilot.pit_guard(obs_at(*above, WOLFKIN, world=True), DOWN) == DOWN,
          "tile 5 in the Riftwild is art, not a pit")
    check(not pilot.dash_into_pit(obs_at(*above, WOLFKIN, world=True), DOWN),
          "and no dash over it is a fall")

    print(f"[pit-crosser] {'FAIL' if FAILS else 'PASS'} ({len(FAILS)} failures)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
