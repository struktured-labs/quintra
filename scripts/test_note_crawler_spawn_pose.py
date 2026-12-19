#!/usr/bin/env python3
"""Live-ROM contract (#1629): a note crawler never spawns where it cannot move.

A crawler is an ENEMY_BUBBLE, and every enemy id from ENEMY_FACET_RAM up
steps by the hero's pose rule (enemy_try_step -> ground_navigation_enemy ->
room_player_position_clear). note_crawler_room_prepare used to check only
the tile under the cell and the plates around it, so lane 2's soak of main
f1956bb15 met a crawler spawned at stage-6 room 118 tile (3, 14). That tile
is floor, but a pose there overlaps the pillar at (4, 14), so every 1 px step
was refused and the crawler sat still while its heading spun.

A door entry hid this, because procgen_repair_enemy_spawns runs after
puzzle_prepare_room_role and moves any body whose pose is blocked. The soak
reached room 118 by a Vault Hand carry instead (room_apply_foyer_warp). That
path prepares the room's puzzle (and so its crawlers) with no repair, and
the frozen pose stayed. So this test reads the crawler where the picker put
it: on entry to procgen_repair_enemy_spawns, before any repair can move it.

The soak's room is a seed rewrite over a stage state, which a fixture boot
can't rebuild. This test makes the same geometry in the deep-switch note
room that test_note_crawlers uses:
  1. A plain entry records the cell the picker chooses.
  2. A second entry pokes a pillar into the tile east of that cell, inside a
     hook on note_crawler_room_prepare (the room is built, nothing is spawned
     yet). The cell still passes the old tile test but no longer fits a pose.
  3. The picker must choose another cell, and the crawler must roam.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_note_crawlers as nc  # noqa: E402
import test_puzzles as tp  # noqa: E402

BGT_PILLAR = 21
STAGE = 6
NOI = tp.ROM.with_suffix(".noi").read_text()


def sym(name):
    return int(re.search(rf"DEF {re.escape(name)} 0x([0-9A-Fa-f]+)", NOI).group(1), 16)


PREPARE = sym("_note_crawler_room_prepare")
PREPARE_BANK = sym("b_note_crawler_room_prepare")
REPAIR = sym("_procgen_repair_enemy_spawns")
REPAIR_BANK = sym("b_procgen_repair_enemy_spawns")


def enter(poke_east_of=None):
    """Enter the stage's note room; return (pb, the crawler's spawn cell)."""
    spawn = {}
    boot = nc.boot_to_stage

    def hooked_boot(*a, **k):
        pb, ram, entry = boot(*a, **k)

        def on_prepare(_ctx):
            if poke_east_of is None or not pb.memory[nc.PLATES_N]:
                return
            bx, by = poke_east_of
            pb.memory[tp.TM + by * 20 + bx + 1] = BGT_PILLAR

        def on_repair(_ctx):
            # The picker's own choice: a foyer warp keeps exactly this pose.
            if not spawn:
                for ep in nc.crawlers(pb):
                    spawn[ep] = (nc.get16(pb, ep + 3), nc.get16(pb, ep + 7))
        pb.hook_register(PREPARE_BANK, PREPARE & 0xFFFF, on_prepare, None)
        pb.hook_register(REPAIR_BANK, REPAIR & 0xFFFF, on_repair, None)
        return pb, ram, entry

    nc.boot_to_stage = hooked_boot
    try:
        pb = nc.enter_note_room(STAGE)
    finally:
        nc.boot_to_stage = boot
    assert len(spawn) == 1, f"expected one crawler on stage {STAGE}, saw {spawn}"
    (x, y), = spawn.values()
    assert x % 8 == 0 and y % 8 == 0, f"spawn pose {(x, y)} is not on a cell"
    return pb, (x >> 3, y >> 3)


def roams(pb, frames=240):
    """Distinct poses the crawler holds over `frames` (champion parked)."""
    ep, = nc.crawlers(pb)
    seen = set()
    for _ in range(frames):
        pb.memory[tp.PL + 15] = 120
        pb.tick()
        seen.add((nc.get16(pb, ep + 3), nc.get16(pb, ep + 7)))
    return seen


def main():
    results = []
    pb, cell = enter()
    moved = len(roams(pb))
    pb.stop(save=False)
    results.append((f"control: the picker chooses cell {cell} and the crawler roams "
                    f"({moved} poses in 240 frames)", moved >= 40))

    bx, by = cell
    pb, again = enter(poke_east_of=cell)
    tile = pb.memory[tp.TM + by * 20 + bx + 1]
    moved = len(roams(pb))
    pb.stop(save=False)
    results.append((f"the pillar is in place east of {cell} (tile {tile})", tile == BGT_PILLAR))
    results.append((f"with a pillar east of {cell} a pose there can't move, so the picker "
                    f"chooses another cell (got {again})", again != cell))
    results.append((f"and it roams ({moved} poses in 240 frames)", moved >= 40))

    for name, ok in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    ok = all(ok for _, ok in results)
    print(f"[note-crawler-spawn-pose] {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
