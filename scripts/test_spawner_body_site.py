#!/usr/bin/env python3
"""A spawn crystal never lands on the tiles a body's step test reads (#1633).

puzzle_spawner_prepare (#1280) runs after note_crawler_room_prepare and
writes BGT_SPAWN_LIVE, a tile that is not walkable. site_ok kept sites clear
of the hero and pickups but not of bodies, and a body standing on a crystal
can be pinned: a 1 px step keeps most of the tiles it stood on. A door
entry's procgen_repair_enemy_spawns moves such a body afterwards, but a foyer
warp (the Vault Hand carry) runs no repair, so a note crawler there would
freeze as #1629's did.

The tiles are those of enemy_spawn_position_clear's rule (procgen_spawn.c):
  - a ground body (ground_navigation_enemy): x+2..x+13 by y+8..y+15;
  - any other walker: its corners, x+1..x+ext by y+1..y+ext (ext 14 on a
    wide hitbox axis, else 6; 14 for the Flutterbat).

The test uses test_puzzle_spawner's stage-5 Trial, which always has a
source.
1. An unhooked entry records the site the crystal takes.
2. A second entry moves one of the room's guards at puzzle_spawner_prepare,
   only in the Trial room, to a pose whose tiles cover that site under
   either rule. At procgen_repair_enemy_spawns entry, before the repair can
   move it, no crystal may lie on its tiles. On main the crystal lands there;
   fixed, the spawner takes another site or none.
3. Positive control: a third entry stands the guard 3 tiles to the side of
   the site, clear of it under either rule, and the crystal must still land
   on the site. A rule wider than the body's own tiles (or one refusing
   every site) would fail here.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_puzzles as tp  # noqa: E402
import test_puzzle_spawner as ts  # noqa: E402
import pyboy as _pb  # noqa: E402

noi = tp.ROM.with_suffix(".noi").read_text()
ENT_ENEMY = 2
GROUND_NAMES = ("ENEMY_BLUE_CRAWLER", "ENEMY_HORNET", "ENEMY_SKELETON",
                "ENEMY_GLOAM_LEECH", "ENEMY_RIFT_CANTOR")

failures: list[str] = []


def check(ok: bool, label: str) -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    if not ok:
        failures.append(label)


def sym(name: str) -> int:
    return int(re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", noi).group(1), 16)


def enemy_ids() -> dict:
    text = (ts.ROOT / "src/generated/enemies.h").read_text()
    return {m.group(1): int(m.group(2))
            for m in re.finditer(r"#define (ENEMY_\w+)\s+(\d+)\b", text)}


IDS = enemy_ids()
GROUND = {IDS[n] for n in GROUND_NAMES}


def body_tiles(x, y, kind, hitbox):
    """The tiles site_ok keeps a crystal off, by the body's own rule."""
    if kind in GROUND or kind >= IDS["ENEMY_FACET_RAM"]:
        x0, x1, y0, y1 = x + 2, x + 13, y + 8, y + 15
    else:
        ex = 14 if hitbox >> 4 >= 10 else 6
        ey = 14 if hitbox & 15 >= 10 else 6
        if kind == IDS["ENEMY_FLUTTERBAT"]:
            ex = ey = 14
        x0, x1, y0, y1 = x + 1, x + ex, y + 1, y + ey
    return {(c, r) for c in range(x0 >> 3, (x1 >> 3) + 1)
            for r in range(y0 >> 3, (y1 >> 3) + 1)}


def get16(m, a):
    v = m[a] | m[a + 1] << 8
    return v - 0x10000 if v & 0x8000 else v


def crystals(pb):
    """Every BGT_SPAWN_LIVE tile in the room (the court is up to 31x31)."""
    w = 31 if pb.memory[tp.WORLD_W] == 248 else 20
    h = 31 if w == 31 else 17
    return [(x, y) for y in range(h) for x in range(w)
            if ts.tile(pb, x, y) & 0x7F == ts.BGT_SPAWN_LIVE]


def hooked_entry(trial, pose):
    """Enter the Trial with one guard moved to ``pose`` as the spawner runs;
    return (slot, kind, hitbox, pose at the repair, crystals at the repair)."""
    st = {"moved": None, "seen": None}

    def on_prepare(ctx):
        m = ctx.memory
        if m[tp.RS + 1] != trial or st["moved"] is not None:
            return
        for i in range(32):
            ep = tp.EN + i * 28
            if m[ep] == ENT_ENEMY and m[ep + 1] & 1 and m[ep + 19] != 0xB7:
                for k, v in ((3, pose[0]), (7, pose[1])):
                    m[ep + k] = v & 0xFF
                    m[ep + k + 1] = v >> 8 & 0xFF
                st["moved"] = (i, m[ep + 17], m[ep + 25])
                return

    def on_repair(ctx):
        if (st["moved"] is None or st["seen"] is not None
                or ctx.memory[tp.RS + 1] != trial):
            return
        ep = tp.EN + st["moved"][0] * 28
        st["seen"] = ((get16(ctx.memory, ep + 3), get16(ctx.memory, ep + 7)),
                      crystals(ctx))

    real = _pb.PyBoy

    class Hooked(real):
        def __init__(s, *a, **k):
            super().__init__(*a, **k)
            s.hook_register(sym("b_puzzle_spawner_prepare"),
                            sym("_puzzle_spawner_prepare") & 0xFFFF, on_prepare, s)
            s.hook_register(sym("b_procgen_repair_enemy_spawns"),
                            sym("_procgen_repair_enemy_spawns") & 0xFFFF, on_repair, s)

    patched = [m for m in list(sys.modules.values()) if getattr(m, "PyBoy", None) is real]
    for mod in patched:
        mod.PyBoy = Hooked
    try:
        pb = tp.load(5)
        pb.stop(save=False)
    finally:
        for mod in patched:
            mod.PyBoy = real
    if st["moved"] is None or st["seen"] is None:
        return None
    slot, kind, hitbox = st["moved"]
    return slot, kind, hitbox, st["seen"][0], st["seen"][1]


def main() -> int:
    # 1. Where does the crystal go when nothing stands there?
    pb = tp.load(5)
    try:
        sites = ts.sources(pb)
        trial = pb.memory[tp.RS + 1]     # the entry builds other rooms first
    finally:
        pb.stop(save=False)
    check(bool(sites), f"the stage-5 Trial has a source ({sites})")
    if not sites:
        return 1
    sx, sy = sites[0]

    # 2. A guard whose tiles cover the site under either rule:
    # ground x+2..x+13 by y+8..y+15, corners x+1..x+6 (or +14) by y+1..y+6.
    on = (sx * 8 - 1, sy * 8 - 4)
    got = hooked_entry(trial, on)
    check(got is not None, f"a guard was stood over the site {sites[0]} and the "
          f"repair ran after the spawner (a door entry)")
    if got:
        slot, kind, hitbox, pose, cells = got
        tiles = body_tiles(*pose, kind, hitbox)
        check(pose == on, f"the guard (slot {slot}, id {kind}, hitbox {hitbox:#04x}) "
              f"was still at {on} when the spawner ran ({pose})")
        check((sx, sy) in tiles, f"its step test reads the site's tile ({sorted(tiles)})")
        bad = [c for c in cells if c in tiles]
        check(not bad, f"no crystal on the guard's tiles (crystals {cells})")

    # 3. The same guard 3 tiles to the side leaves the site free.
    beside = ((sx + 3) * 8, sy * 8 - 4)
    got = hooked_entry(trial, beside)
    check(got is not None, "the control entry ran")
    if got:
        slot, kind, hitbox, pose, cells = got
        tiles = body_tiles(*pose, kind, hitbox)
        check((sx, sy) not in tiles, f"beside: the guard's tiles miss the site ({sorted(tiles)})")
        check((sx, sy) in cells, f"beside: the crystal still lands on {sites[0]} ({cells})")
    ok = not failures
    print(f"[spawner-body-site] {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
