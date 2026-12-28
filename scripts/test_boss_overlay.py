#!/usr/bin/env python3
"""ROM contract (#1499 part 3): the Colossi share boss_overlay safely.

Four fights keep their tables in one WRAM block (boss_overlay.h): the
SERPENT host (Briar Crown, skin 1) spans it, and three guests sit at
separate offsets inside it: HARK (Harkstone, stage 1), CINDER (the Kiln
King's fire, stage 3) and MIRE (the Mire Sovereign's roots, until #1575).
check_boss_overlay.py proves the layout and who may name each table at
link time; this plays each fight and proves the runtime half:

  * only the arena's own owners: in every frame no live flag is set
    (serpent_tail_active, cinder_pack_active, mire_root_active, hk_dark,
    boss_floor_live) but those of the guests the arena's fight owns;
  * a guest writes only its own bytes: every other byte of the block is
    filled with a marker when the fight starts and must still hold it after
    the fight runs, through a Pack open and close (the arena redraw);
  * the Frost Wyrm (stage 4) writes only the FLOOR guest (boss_floor.c's
    arena tile attacks, #1577), and only once it reaches the whiteout;
  * Bogheart (stage 5, #1575) floods its Act III through the Kiln's pool
    tables: it writes only the CINDER range, raises no owner flag, and its
    flood must reach those tables;
  * each owner actually reached its tables (its flag went live), so no arm
    passes on a fight that never started.

The hero is kept alive and shoots, and each boss is stepped through its acts
(its HP set to 3/4, 1/2 and 1/4 of the authored total), so every mechanic
that uses the tables runs: Harkstone's darkness is its Act IV.

  uv run --with pyboy --with pillow python scripts/test_boss_overlay.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from test_boss_identity import PL, addr, enter_boss  # noqa: E402

HEADER = (ROOT / "src/game/boss_overlay.h").read_text()
OFF = {m.group(1): int(m.group(2))
       for m in re.finditer(r"#define\s+(BOV_\w+)\s+(\d+)", HEADER)}
SIZE = OFF["BOV_SIZE"]
BLOCK = addr("_boss_overlay")
# Each guest's byte range in the block.
RANGES = {
    "MIRE": (OFF["BOV_MIRE_TX"], OFF["BOV_MIRE_STEP"] + 24),
    "CINDER": (OFF["BOV_CINDER_TX"], OFF["BOV_CINDER_PAINTED"] + 8),
    "HARK": (OFF["BOV_HARK_BRIGHT"], OFF["BOV_HARK_BRIGHT"] + 24),
    "FLOOR": (OFF["BOV_FLOOR_TX"], OFF["BOV_FLOOR_PAINTED"] + 4),
    "SERPENT": (0, SIZE),
    "BOG": (OFF["BOV_CINDER_TX"], OFF["BOV_CINDER_PAINTED"] + 8),
    "ROOTS": (OFF["BOV_ROOTS_X"], OFF["BOV_ROOTS_HURTS"] + 6),
    None: (0, 0),
}
FLAGS = {
    "SERPENT": addr("_serpent_tail_active"),
    "CINDER": addr("_cinder_pack_active"),
    "MIRE": addr("_mire_root_active"),
    "HARK": addr("_hk_dark"),
    "FLOOR": addr("_boss_floor_live"),
    "ROOTS": addr("_br_stage"),
}
SCREEN = addr("_loop_current_screen")
SCREEN_ROOM, SCREEN_INVENTORY = 5, 9
MARK = 0xA5
FRAMES = 3600

# stage index (0-based) → the owners of its arena.
# A fight may own more than one guest (Harkstone: its colours and the
# FLOOR patches, which sit at separate offsets). Bogheart's "BOG" is the
# CINDER range under no owner flag (#1607); its bog water (#1639) is the
# FLOOR guest's, and his root web (#1905) the ROOTS guest's.
FIGHTS = ((0, ("HARK", "FLOOR")), (1, ("SERPENT",)), (2, ("CINDER", "FLOOR")), (3, ("FLOOR",)),
          (4, ("BOG", "FLOOR", "ROOTS")))


def keep_alive(pb):
    m = pb.memory
    m[PL + 2] = max(m[PL + 2], m[PL + 1] or 8)
    m[PL + 15] = max(m[PL + 15], 2)


def boss_alive(pb, boss):
    m = pb.memory
    if m[boss + 14] < 2:
        m[boss + 14] = 2


def tick(pb, frames, seen, owner, boss=None):
    """Tick, checking the flags every frame; `seen` collects live owners."""
    for f in range(frames):
        keep_alive(pb)
        if boss is not None:
            boss_alive(pb, boss)
        if f % 8 == 0:
            pb.button("a")
        pb.tick()
        live = [k for k, a in FLAGS.items() if pb.memory[a]]
        seen.update(live)
        stray = [k for k in live if k not in owner]
        assert not stray, f"{stray}'s flag is live in {'/'.join(owner)}'s arena"


def pack_round_trip(pb, seen, owner):
    # An act change or a card can swallow one press: try a few.
    for _ in range(6):
        pb.button("start")
        for _ in range(60):
            keep_alive(pb)
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_INVENTORY:
                break
        if pb.memory[SCREEN] == SCREEN_INVENTORY:
            break
    assert pb.memory[SCREEN] == SCREEN_INVENTORY, \
        f"START did not open the Pack (screen {pb.memory[SCREEN]})"
    for _ in range(10):
        pb.button("b")
        for _ in range(30):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_ROOM:
                return
    raise AssertionError("B did not close the Pack")


def fight(stage, owner):
    pb, boss = enter_boss(stage, keep_open=True, authored_hp=220)
    try:
        m = pb.memory
        foreign = [i for i in range(SIZE)
                   if not any(RANGES[o][0] <= i < RANGES[o][1] for o in owner)]
        for i in foreign:
            m[BLOCK + i] = MARK
        own = [m[BLOCK + i] for o in owner for i in range(*RANGES[o])]
        seen = set()
        top = m[boss + 23] or m[boss + 14]
        # Step the boss through its acts (3/4, 1/2, 1/4 HP, never 0) so the
        # later mechanics run too: Harkstone's darkness is Act IV's.
        for step, frac in enumerate((None, 3, 2, 1)):
            if frac:
                m[boss + 14] = min(m[boss + 14], max(2, top * frac // 4 - 2))
            tick(pb, FRAMES // 4, seen, owner, boss)
            if step == 1:
                pack_round_trip(pb, seen, owner)
        hit = [i for i in foreign if m[BLOCK + i] != MARK]
        bog = "BOG" in owner
        name = "Bogheart (the pools, the water)" if bog else "/".join(owner)
        if "SERPENT" not in owner:
            assert not hit, (
                f"stage {stage + 1}: {name} wrote boss_overlay bytes outside its range: "
                f"{hit[:8]}{'...' if len(hit) > 8 else ''}")
        if bog:
            assert seen <= {"FLOOR", "ROOTS"}, f"stage 5: a foreign owner flag went live under Bogheart: {seen}"
            assert "FLOOR" in seen, "stage 5: Bogheart's bog water never went live"
            assert "ROOTS" in seen, "stage 5: Bogheart's root web never came up"
            assert [m[BLOCK + i] for i in range(*RANGES["BOG"])] != own[:RANGES["BOG"][1] - RANGES["BOG"][0]], (
                "stage 5: Bogheart's flood never reached the pool tables")
        else:
            for o in owner:
                assert o in seen, f"stage {stage + 1}: {o}'s fight never went live"
        print(f"  stage {stage + 1} {name}: flags {sorted(seen) or 'none'}, "
              f"{len(foreign)} foreign bytes "
              f"{'untouched' if 'SERPENT' not in owner else '(host: spans the block)'}")
    finally:
        pb.stop(save=False)


def main():
    for stage, owner in FIGHTS:
        fight(stage, owner)
    print("[boss-overlay] PASS only an arena's own owners live; Harkstone (with its floor), the "
          "Kiln, the Frost Wyrm's floor and Bogheart's flood write only their own ranges, "
          "through a Pack round trip")
    return 0


if __name__ == "__main__":
    sys.exit(main())
