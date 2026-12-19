#!/usr/bin/env python3
"""qa_sweep's in_wall detector judges the cart's collision, not the pilot's
keep-out overlays (#1595).

observation_grid paints the pilot's keep-out cells over floor the cart walks:
the Kiln King's hurt box as KILN_BODY_AS (126, #1480), and the huge Hydra's
coil and Hexa's limbs as BGT_WALL (2, #1391/#1300). The pilot routes round
them, but a lurch, a charge or a knockback can put a hero there, and to the
cart it stands on floor. On main e363c7cc0, lane 4's soak raised 54 in_wall
events, every one a hero in the Kiln King's box in room 62, with tile 126
under its feet.

Synthetic part, no ROM. In a 20x17 room of plain floor, for a hero at (67, 72):

  * the Kiln King's box over the hero: the pilot reads the pose closed,
    in_wall reads it open;
  * the same for a Hexa limb;
  * a standing huge boss's statue (GOLEM_STATUE_BOX, the observation's
    statue_box) is a real wall the tilemap never shows: a hero's feet in it
    are in a wall, with the pilot's Hydra coil overlay or without any
    overlay (the Golem), and a hero just below it, feet clear, is not, even
    where the Hydra overlay used to close the pose;
  * a real brick wall (2) under the same probes: still in a wall, overlay or
    not (the overlay flag must not open the cart's own walls).

Live part, on the ROM, in the huge Golem's and the huge Hydra's arenas: the
observation's statue_box is the cart's gh_box, and a hero walking north
under the statue stops where in_wall says the wall starts (open where it
stopped, closed a pixel further north).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qa_sweep  # noqa: E402
import run_pyboy_checkpoints as rpc  # noqa: E402

W, H = rpc.ROOM_W, rpc.ROOM_H
FLOOR, WALL = 1, 2
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def room(hostiles: list[dict], walls: tuple = ()) -> dict:
    tiles = [FLOOR] * (W * H)
    for x, y in walls:
        tiles[y * W + x] = WALL
    return {"tiles": tiles, "hostiles": hostiles}


def in_wall_clear(obs: dict, px: int, py: int) -> bool:
    return qa_sweep.hero_pose_open(rpc.pose_open, dict(obs, x=px, y=py), px, py, set())


def pilot_open(obs: dict, px: int, py: int) -> bool:
    return rpc.pose_open(dict(obs, x=px, y=py), px, py)


def live() -> None:
    from quintra_pyboy_env import QuintraPyBoyEnv
    from test_boss_identity import PL, ROM, enter_boss, put16
    env = QuintraPyBoyEnv(ROM)
    g = env.addrs["_reach_queue"] + 646                     # SCRATCH_GOLEM
    for stage, name in ((6, "Golem"), (7, "Hydra")):
        pb, _boss = enter_boss(stage, keep_open=True)
        env.pb.stop(save=False)
        env.pb = pb
        box = tuple(pb.memory[g + 15 + i] for i in range(4))  # gh_box x, y, w, h
        obs = env.observe()
        check(obs["statue_box"] == box and box[2] > 0,
              f"the {name}'s statue_box {obs['statue_box']} is the cart's gh_box {box}")
        bx, by, bw, bh = box
        put16(pb, PL + 9, (bx + bw // 2) * 8)
        put16(pb, PL + 11, (by + bh) * 8 + 16)
        pb.button_press("up")
        for _ in range(60):
            pb.memory[PL + 15] = 255                       # i-frames
            pb.tick()
        pb.button_release("up")
        pb.tick()
        obs = env.observe()
        x, y = obs["x"], obs["y"]
        check(y + 8 == (by + bh) * 8, f"the {name}'s statue stops the hero at its foot (y={y})")
        check(in_wall_clear(obs, x, y), f"the hero at the {name}'s foot is not in a wall")
        check(not in_wall_clear(obs, x, y - 1), f"a pixel further north is in the {name}'s wall")
    env.pb.stop(save=False)


def main() -> int:
    rpc._move["walkable"] = rpc.WALKABLE
    px, py = 67, 72     # probes in columns 8 and 10, feet in row 10

    # Kiln King: kiln_body_cells covers columns tx+1..tx+6, rows ty+1..ty+5.
    kiln = room([{"kind": 0, "x": 56, "y": 64, "kiln_box": (56, 64)}])
    cells = rpc.kiln_body_cells(kiln, W, H)
    check((8, 10) in cells and (10, 10) in cells, "the fixture's Kiln box covers the hero's feet")
    check(not pilot_open(kiln, px, py), "the pilot keeps out of the Kiln King's box")
    check(in_wall_clear(kiln, px, py), "a hero in the Kiln King's box is not in a wall")

    # Huge Hydra: the cart's statue box is columns 8..19, rows 1..5
    # (hydra_huge.c, gh_box); the pilot's coil overlay is rows 1..6.
    hydra = dict(room([{"kind": 0, "x": 96, "y": 16, "hydra_heads": []}]),
                 statue_box=(8, 1, 12, 5))
    check(not pilot_open(hydra, 82, 32), "the pilot keeps out of the Hydra coil")
    check(not in_wall_clear(hydra, 82, 32),
          "a hero with its feet in the Hydra's statue box is in a wall")
    check(not pilot_open(hydra, 82, 44), "the pilot's coil overlay closes the row below the box")
    check(in_wall_clear(hydra, 82, 44),
          "a hero under the Hydra's box, feet in row 6, is not in a wall")
    # The Golem: a statue box and no pilot overlay at all.
    golem = dict(room([]), statue_box=(6, 2, 8, 6))
    check(not in_wall_clear(golem, 60, 40), "a hero with its feet in the Golem's statue is in a wall")
    check(in_wall_clear(golem, 60, 64), "a hero below the Golem's statue is not in a wall")
    check(in_wall_clear(room([]), 60, 40), "the same pose with no statue standing is open")

    # Hexa: a limb centred on the hero's hurtbox.
    hexa = room([{"kind": 0, "x": 0, "y": 0, "hexa_limbs": [(px + 8, py + 12)]}])
    check(not pilot_open(hexa, px, py), "the pilot keeps off a Hexa limb")
    check(in_wall_clear(hexa, px, py), "a hero on a Hexa limb is not in a wall")

    # The cart's own walls stay walls, with an overlay present or not.
    walled = room([{"kind": 0, "x": 56, "y": 64, "kiln_box": (56, 64)}],
                  walls=((10, 10), (11, 10), (10, 11), (11, 11)))
    check(not in_wall_clear(walled, px, py), "a hero overlapping brick wall is still in a wall")
    check(not in_wall_clear(room([], walls=((10, 10), (11, 10))), px, py),
          "brick wall with no overlay is still a wall")
    live()
    print(f"{'FAIL' if failures else 'PASS'} test_qa_sweep_in_wall_overlay "
          f"({len(failures)} failure{'s' if len(failures) != 1 else ''})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
