#!/usr/bin/env python3
"""#1495: the pilot steps off loose floor that is cracking under it.

From Toxic Mire on, a pit room lays some pit-field cells as moving holes
(trap_holes.c, #1379). Loose floor cracks the moment the feet touch it
(BGT_CRACKING, tile 42, with a hit click) and falls away into a pit
CRUMBLE_CRACK_PASSES later; a trapdoor shows BGT_HATCH_WARN (44, a tick)
before it opens. A hero who steps off lives, so the cart is fair. Tiles 40..54
are in the pilot's WALKABLE (they are Hexa's body art too, #861), and the
pilot read a cracking cell as plain floor: lane 5's #1495 soak lost three
heroes to pits, all on Bloodmoon room 165's crumble field (Picsean and Sauran
court seed 1, Vespine entry seed 1). On main 28beb8d36 Sauran's still falls:
from frame 3619 it stands on a cracking cell, firing at two Shades, until the
cell opens under it at 3648 and the fall takes all 14 HP.

The pilot now reads a moving hole in its warning as HAZARD_FLOOR
(observation_grid), steps off one under its feet (fading_escape) and keeps
off one (onto_fading_plate), as #1227 does for Stage 6's warning plates.
Only a room with moving cells (the observation's hole_count,
trap_holes.count) reads 42/44 that way. Two arms:

  unit  a compact room with one 2x2 cell: a cracking cell or a warning hatch
        reads as HAZARD_FLOOR, fading_escape takes an edge off it (from a
        corner quarter walled in by pits, through the cell), a step onto it
        is refused. Intact loose floor, a room without moving cells
        (Hexa's art) and the Riftwild change nothing.
  live  on this ROM, qa_sweep's pilot plays each TASKS run. The hero must
        stand with its feet on a cracking cell at least once (the proof that
        the run met the hazard) and never fall into a pit, up to PROOF_TAIL
        frames after that first crack. One proven run is enough; a run whose
        route never meets a cracking cell, or that dies off the holes,
        proves nothing, and the arm tries the next. On main the first task falls at frame 3648.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow --with numpy python scripts/test_pilot_crumble_floor.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as rp  # noqa: E402

FLOOR, WALL = 1, 2
CRUMBLE, CRACKING, HATCH, HATCH_WARN = 41, 42, 43, 44
CELL = (8, 8)                 # top-left tile of the 2x2 hole cell
# (hero, state kind, seed): the soak's three room-165 falls, Sauran's first: it still
# falls on main 28beb8d36.
TASKS = (("sauran", "court", 1), ("picsean", "court", 1), ("vespine", "entry", 1))
MAX_FRAMES = 4800
PROOF_TAIL = 240              # frames: CRUMBLE_CRACK_PASSES is 30, with room


def room(cell_tile: int, hole_count: int = 1, world_mode: bool = False,
         feet: tuple[int, int] = (66, 66)) -> dict:
    """A compact room, walls round plain floor, with the cell at CELL. `feet`
    is the feet centre (x + 8, y + 12) in pixels."""
    tiles = []
    for y in range(rp.ROOM_H):
        for x in range(rp.ROOM_W):
            edge = x in (0, rp.ROOM_W - 1) or y in (0, rp.ROOM_H - 1)
            tiles.append(WALL if edge else FLOOR)
    cx, cy = CELL
    for dy in (0, 1):
        for dx in (0, 1):
            tiles[(cy + dy) * rp.ROOM_W + cx + dx] = cell_tile
    return {"tiles": tiles, "x": feet[0] - 8, "y": feet[1] - 12,
            "hole_count": hole_count, "world_mode": world_mode,
            "stage_event_kind": 0, "hostiles": []}


def cell_tiles(obs: dict) -> list[int]:
    tiles, width, _ = rp.observation_grid(obs)
    cx, cy = CELL
    return [tiles[(cy + dy) * width + cx + dx] for dy in (0, 1) for dx in (0, 1)]


def unit_arm() -> list[str]:
    errors = []
    for tile in (CRACKING, HATCH_WARN):
        on = room(tile)
        if cell_tiles(on) != [rp.FADING_PLATE_AS] * 4:
            errors.append(f"tile {tile}: observation_grid reads the cell as "
                          f"{cell_tiles(on)}, not hazard floor")
        # Feet centre (66, 66): tile (8, 8), 3 px from its left and top
        # edges, so LEFT and UP are the nearest ways off.
        esc = rp.fading_escape(on, rp.move_walkable(on, set()))
        if esc not in (rp.ACTION_LEFT, rp.ACTION_UP):
            errors.append(f"tile {tile}: fading_escape on the cell gave "
                          f"{esc}, not LEFT or UP")
        # Feet centre (63, 66): tile (7, 8), 1 px from the cell.
        beside = room(tile, feet=(63, 66))
        if not rp.onto_fading_plate(beside, rp.ACTION_RIGHT):
            errors.append(f"tile {tile}: a step RIGHT onto the cell was not refused")
        if rp.onto_fading_plate(beside, rp.ACTION_LEFT):
            errors.append(f"tile {tile}: a step LEFT, away from the cell, was refused")
        if rp.onto_fading_plate(on, rp.ACTION_LEFT):
            errors.append(f"tile {tile}: a step off the cell was refused")
    # A corner quarter of a cell inside a pit field: outward is pit, inward
    # the cell's own cracking quarters. Feet centre (77, 77): tile (9, 9).
    corner = room(CRACKING, feet=(77, 77))
    for x, y in ((10, 8), (10, 9), (10, 10), (9, 10), (8, 10), (7, 10)):
        corner["tiles"][y * rp.ROOM_W + x] = rp.BGT_PIT
    esc = rp.fading_escape(corner, rp.move_walkable(corner, set()))
    if esc not in (rp.ACTION_LEFT, rp.ACTION_UP):
        errors.append(f"corner quarter in a pit field: fading_escape gave {esc}, "
                      "not a way through the cell (LEFT or UP)")
    for name, obs in (("intact loose floor", room(CRUMBLE)),
                      ("a shut hatch", room(HATCH)),
                      ("no moving cells (Hexa art)", room(CRACKING, hole_count=0)),
                      ("the Riftwild", room(CRACKING, world_mode=True))):
        if cell_tiles(obs) != [obs["tiles"][CELL[1] * rp.ROOM_W + CELL[0]]] * 4:
            errors.append(f"{name}: observation_grid changed the cell to {cell_tiles(obs)}")
        if rp.fading_escape(obs, rp.move_walkable(obs, set())):
            errors.append(f"{name}: fading_escape moved the hero")
        if rp.onto_fading_plate(room(obs["tiles"][CELL[1] * rp.ROOM_W + CELL[0]],
                                     obs["hole_count"], obs["world_mode"],
                                     feet=(63, 66)), rp.ACTION_RIGHT):
            errors.append(f"{name}: a step onto the cell was refused")
    return errors


def live_run(hero: str, kind: str, seed: int) -> tuple[str, str]:
    """('proven' | 'unproven' | 'fell', detail)."""
    from quintra_pyboy_env import QuintraPyBoyEnv
    from qa_sweep import DIALOG, ROOM, seed_run

    state = ROOT / "tmp" / "stage-states" / f"quintra-stage-08-{kind}-{hero}.pyboy"
    env = QuintraPyBoyEnv(ROOT / "rom" / "working" / "quintra.gbc")
    env.load_state(state)
    pb, mem = env.pb, env.pb.memory
    seed_run(mem, env.addrs["_run_state"], seed)
    rp.reset_pilot()
    cracked_at = None
    for frame in range(MAX_FRAMES):
        screen = mem[env.addrs["_loop_current_screen"]]
        action = 0
        if screen == ROOM:
            obs = env.observe()
            tiles, width, _ = rp.raw_grid(obs)
            fx, fy = (obs["x"] + 8) // 8, (obs["y"] + 12) // 8
            on = tiles[fy * width + fx] if obs.get("hole_count") else -1
            if on == rp.BGT_PIT:
                return "fell", (f"{hero} {kind} seed {seed}: feet on an open hole in "
                                f"room {obs['room']} at frame {frame}")
            if obs["hp"] == 0:
                # A death off the holes (the Shades) is not this test's.
                return "unproven", (f"{hero} {kind} seed {seed}: died off the holes "
                                    f"in room {obs['room']} at frame {frame}")
            if on == rp.BGT_CRACKING and cracked_at is None:
                cracked_at = frame
            if cracked_at is not None and frame - cracked_at >= PROOF_TAIL:
                return "proven", (f"{hero} {kind} seed {seed}: cracked a cell at frame "
                                  f"{cracked_at} in room {obs['room']} and stepped off")
            action = rp.controller_action(obs, frame)
        elif screen == DIALOG and frame % 16 < 4:
            action = 0x10
        env._set_action(action)
        pb.tick()
    if cracked_at is not None:
        return "proven", f"{hero} {kind} seed {seed}: cracked a cell at frame {cracked_at}, ran out the clock"
    return "unproven", f"{hero} {kind} seed {seed}: never stood on a cracking cell"


def main() -> int:
    errors = unit_arm()
    if errors:
        print("FAIL unit:\n  " + "\n  ".join(errors))
        return 1
    print("unit: a cracking cell or warning hatch is hazard floor, left and kept off")
    notes = []
    for hero, kind, seed in TASKS:
        verdict, detail = live_run(hero, kind, seed)
        if verdict == "fell":
            print(f"FAIL live: {detail} (#1495)")
            return 1
        notes.append(detail)
        if verdict == "proven":
            print(f"PASS: {detail}")
            return 0
    print("FAIL live: no run met a cracking cell; re-pin TASKS:\n  " + "\n  ".join(notes))
    return 1


if __name__ == "__main__":
    sys.exit(main())
