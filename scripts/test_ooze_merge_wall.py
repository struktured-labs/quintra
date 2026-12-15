#!/usr/bin/env python3
"""A Rift Ooze reformed from its two fragments never lands in a wall (#1262).

ooze_fragment_update merges two return-phase fragments into a reformed Ooze
at their midpoint. A fragment is a Blue Crawler and walks by the hero's
feet rule, so its top may overlap the wall row in front of it; the Ooze
must keep all four corners of its 6x6 box on walkable tiles. Two fragments
2 px apart under a wall row merged into an Ooze inside the wall: it never
moved and could not be shot (qa114: stage-9 room 193, 760 frames, the
#1059 soft-lock by the merge path). The merge now settles the pose with
ooze_fragment_settle, as the split does.

This loads a stage-9 entry court (room 191), clears its enemies, puts the
hero just below a wall tile with floor under it (the camera follows), and
writes two return-phase fragments 2 px apart under that tile, at CANDIDATES
spots spread over the court. For each, after the merge:
  * the reformed Ooze's corner samples (enemy_try_step's non-ground rule)
    are all walkable;
  * it moves within MOVE_FRAMES.
Main reforms it at the midpoint (corners in the wall) and it never moves.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow --with numpy python scripts/test_ooze_merge_wall.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402
from run_pyboy_checkpoints import FULL_BODY_BLOCKERS, WALKABLE  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
STATE = ROOT / "tmp/stage-states/quintra-stage-09-entry-sauran.pyboy"
ENEMY_RIFT_OOZE, ENEMY_BLUE_CRAWLER, AUX_FRAGMENT = 15, 0, 0x4F
ENT_ENEMY = 2
MERGE_FRAMES, MOVE_FRAMES, CAMERA_FRAMES = 30, 300, 90
CANDIDATES = 3                  # wall spots tried, spread over the court


def noi() -> dict[str, int]:
    out = {}
    for line in open(ROOT / "rom/working/quintra.noi"):
        p = line.split()
        if len(p) == 3 and p[0] == "DEF":
            out[p[1]] = int(p[2], 16)
    return out


def write_fragment(mem, base: int, x: int, y: int) -> None:
    rec = [0] * 28
    rec[0], rec[1] = ENT_ENEMY, 0x07          # ACTIVE | ALIVE | ON_SCREEN
    rec[3], rec[4] = x & 0xFF, (x >> 8) & 0xFF
    rec[7], rec[8] = y & 0xFF, (y >> 8) & 0xFF
    rec[14] = 2                               # hp, as the split sets
    rec[17], rec[18], rec[19] = ENEMY_BLUE_CRAWLER, 0, AUX_FRAGMENT  # return phase
    rec[25], rec[26] = 0x66, 1                # 6x6 box, damage
    for k, v in enumerate(rec):
        mem[base + k] = v


def world(obs: dict) -> tuple[list[int], int, int]:
    """The room's tile map in entity (world) coordinates: a wide court's
    world map, else the 20x17 view."""
    ww, wh = obs.get("world_width") or 160, obs.get("world_height") or 136
    if ww > 160 or wh > 136:
        return [t & 0x7F for t in obs["world_tiles"]], ww // 8, wh // 8
    return list(obs["tiles"]), 20, 17


def spots(obs: dict) -> list[tuple[int, int]]:
    """(x, y) midpoints: one plain wall tile (c, r-1) over floor, so the
    crawlers' feet (y+8, y+15, x+2..x+15) stand on floor rows r, r+1 while
    their tops and the Ooze's top corners (y+1, columns x+1 and x+6, both in
    column c) sit in the wall tile. Rows r+2, r+3 are floor too: the hero
    stands there (see trial). y >= 8, as enemy_try_step requires."""
    tiles, tw, th = world(obs)
    out = []
    for r in range(2, th - 4):
        for c in range(1, tw - 3):
            wall = tiles[(r - 1) * tw + c]
            tops = [tiles[(r - 1) * tw + c + k] for k in range(3)]
            floor = [tiles[(r + j) * tw + c + k] for j in range(4) for k in range(3)]
            if wall not in WALKABLE and wall != 3 \
                    and not any(t in FULL_BODY_BLOCKERS for t in tops) \
                    and all(t in WALKABLE for t in floor):
                out.append((c * 8 + 1, r * 8 - 6))
    return out


def ooze_corners_clear(tiles: list[int], tw: int, x: int, y: int) -> bool:
    for px, py in ((x + 1, y + 1), (x + 6, y + 1), (x + 1, y + 6), (x + 6, y + 6)):
        if tiles[(py // 8) * tw + px // 8] not in WALKABLE:
            return False
    return True


def trial(spot: tuple[int, int], addrs: dict[str, int]) -> tuple[bool, str]:
    env = QuintraPyBoyEnv(ROM)
    env.load_state(STATE)
    mem = env.pb.memory
    for _ in range(600):                      # the room shown (#1029)
        if not mem[addrs["_palette_veil"]]:
            break
        env.pb.tick()
    tiles, tw, _ = world(env.observe())
    ent = addrs["_entities"]
    for s in range(32):                       # only our two fragments
        if mem[ent + s * 28] == ENT_ENEMY:
            mem[ent + s * 28 + 1] = 0
            mem[ent + s * 28] = 0
    x, y = spot
    pl = addrs["_player"]                     # the hero two rows below: the
    hx, hy = x - 1, y + 22                    # camera brings the spot on screen
    mem[pl + 9], mem[pl + 10] = hx & 0xFF, hx >> 8
    mem[pl + 11], mem[pl + 12] = hy & 0xFF, hy >> 8
    for _ in range(CAMERA_FRAMES):
        env.pb.tick()
    free = [s for s in range(1, 32) if not (mem[ent + s * 28 + 1] & 1)][:2]
    write_fragment(mem, ent + free[0] * 28, x - 1, y)
    write_fragment(mem, ent + free[1] * 28, x + 1, y)
    b = ent + free[1] * 28                    # the higher slot resolves the merge
    for f in range(MERGE_FRAMES):
        env.pb.tick()
        if mem[b + 17] == ENEMY_RIFT_OOZE:
            break
    else:
        live = [s for s in free if mem[ent + s * 28 + 1] & 1]
        return False, f"no merge in {MERGE_FRAMES} frames (fragments live: {live}): fixture moved"
    pos = (mem[b + 3] | mem[b + 4] << 8, mem[b + 7] | mem[b + 8] << 8)
    clear = ooze_corners_clear(tiles, tw, *pos)
    moved = None
    for f in range(MOVE_FRAMES):
        env.pb.tick()
        if not (mem[b + 1] & 1):
            break
        now = (mem[b + 3] | mem[b + 4] << 8, mem[b + 7] | mem[b + 8] << 8)
        if now != pos:
            moved = f + 1
            break
    ok = clear and moved is not None
    return ok, (f"midpoint {(x, y)}: reformed at {pos}, corners "
                f"{'clear' if clear else 'IN A WALL'}, "
                f"{'moved at +%d' % moved if moved else 'never moved in %d frames' % MOVE_FRAMES}")


def main() -> int:
    addrs = noi()
    env = QuintraPyBoyEnv(ROM)
    env.load_state(STATE)
    for _ in range(600):
        if not env.pb.memory[addrs["_palette_veil"]]:
            break
        env.pb.tick()
    found = spots(env.observe())
    if not found:
        print("FAIL fixture moved: no wall tile over open floor in the court")
        return 1
    ok = True
    picks = [found[k * (len(found) - 1) // max(1, CANDIDATES - 1)]
             for k in range(min(CANDIDATES, len(found)))]
    for spot in dict.fromkeys(picks):
        good, why = trial(spot, addrs)
        print(("  ok   " if good else "  FAIL ") + why)
        ok &= good
    print("[ooze-merge-wall] " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
