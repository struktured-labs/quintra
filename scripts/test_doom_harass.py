#!/usr/bin/env python3
"""A safe cell is held, not rested on: the Doom omen harasses it (#2083).

Carmelo, beta261: in a Colossus's room-wide Doom the blue safe cells were too
comfortable. Every boss paused its own attacks for the omen and the omen
cleared the shots in flight, so a hero who stood on a cell saw nothing coming.
Now every omen opens lanes across the cell the hero holds (boss_doom_harass.c).

Live ROM. Each of the nine Colossi runs its own omen (test_doom_tiles.omen),
and Hexa Dragmar's sanctum runs the Six-fold Breath; the hero stands at the
middle of a safe cell. Asked of every boss, on Normal:
  * at least two harassment shots (DOOM_HARASS_TAG) fly in the omen, the
    Blood Hydra's included (she clears every other hostile shot each tick);
  * each is warned: a spark (FX tile SPR_FX_IMPACT) on its lane, one tile
    outside the cell, at least H_WARN - 2 frames before the shot exists;
  * each lane crosses the hero's cell along the cell's shorter side, and the
    cell is at least two tiles long the other way, so one step dodges it;
  * none starts in the omen's first H_GRACE frames (time to reach a cell).
On Easy (the Frost Wyrm) the warning is longer and the lanes fewer. A hit
costs HP but no knockback: it never throws the hero off the cell.

  PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
      uv run --with pyboy --with pillow python scripts/test_doom_harass.py
"""
import re
import sys
from pathlib import Path

import test_doom_tiles as tiles
import test_hexa_breath as hexa
from test_boss_identity import EN, PL, enter_boss, put16
from test_boss_menu_white import DOOM, DOOM_STATE, OMEN

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "src/game/boss_doom_harass.c").read_text()
HDR = (ROOT / "src/game/boss_doom_harass.h").read_text()


def const(text, name):
    return int(re.search(rf"#define {name}\s+(0x[0-9A-Fa-f]+|\d+)", text).group(1), 0)


TAG = const(HDR, "DOOM_HARASS_TAG")
WARN, GRACE = const(SRC, "H_WARN"), const(SRC, "H_GRACE")
FX_IMPACT, ENT_PROJECTILE, ENT_FX = 33, 1, 4
NAMES = ("Harkstone", "Briar Crown", "Kiln King", "Frost Wyrm", "Bogheart",
         "Duskharrow", "Sun Golem", "Blood Hydra", "The Unnamer")
FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def rects(pb):
    n = pb.memory[DOOM + 3]
    return [tuple(pb.memory[DOOM + 4 + i * 4 + k] for k in range(4)) for i in range(n)]


def stand(pb, rect):
    """Feet (x + 8, y + 12) at the middle of the cell; never hurt."""
    x, y, w, h = rect
    put16(pb, PL + 9, (x * 8 + w * 4) - 8)
    put16(pb, PL + 11, (y * 8 + h * 4) - 12)
    pb.memory[PL + 2] = pb.memory[PL + 1]
    pb.memory[PL + 15] = 120


def scan(pb):
    shots, sparks = {}, set()
    for i in range(32):
        e = EN + i * 28
        if not pb.memory[e + 1] & 1:
            continue
        t = pb.memory[e]
        if t == ENT_PROJECTILE and not pb.memory[e + 1] & 0x10 and pb.memory[e + 22] == TAG:
            shots[i] = (pb.memory[e + 3] | pb.memory[e + 4] << 8,
                        pb.memory[e + 7] | pb.memory[e + 8] << 8,
                        pb.memory[e + 17])       # x, y, angle
        elif t == ENT_FX and pb.memory[e + 12] == FX_IMPACT:
            sparks.add((i, (pb.memory[e + 3] | pb.memory[e + 4] << 8) >> 3,
                        (pb.memory[e + 7] | pb.memory[e + 8] << 8) >> 3))
    return shots, sparks


def watch(pb, name, step, warn=WARN, grace=GRACE):
    """Hold a cell through the omen; judge every harassment shot."""
    cells = rects(pb)
    check(bool(cells), f"{name}: the omen has safe cells")
    if not cells:
        return 0
    rect = max(cells, key=lambda r: min(r[2], r[3]) * 8 + max(r[2], r[3]))
    x0, y0, w, h = rect
    seen, first_spark, frame = {}, {}, 0
    while pb.memory[DOOM_STATE] == OMEN and frame < 400:
        stand(pb, rect)
        step(pb)
        frame += 1
        shots, sparks = scan(pb)
        for _i, sx, sy in sparks:
            first_spark.setdefault((sx, sy), frame)
        for i, (sx, sy, angle) in shots.items():
            if (i, angle) not in seen:
                seen[(i, angle)] = (frame, sx, sy, angle)
    check(len(seen) >= 2, f"{name}: {len(seen)} harassment shots in the omen (want 2+)")
    for (_i, _a), (f, sx, sy, angle) in sorted(seen.items(), key=lambda kv: kv[1][0]):
        row = angle in (8, 24)                  # east / west: along a row
        tx, ty = (sx + 2) >> 3, (sy + 2) >> 3
        lane_ok = (y0 <= ty < y0 + h) if row else (x0 <= tx < x0 + w)
        long_side = h if row else w
        check(lane_ok and long_side >= 2,
              f"{name}: shot at frame {f} runs {'a row' if row else 'a column'} through the "
              f"cell {rect} with room to step aside ({long_side} tiles)")
        warned = [sf for (cx, cy), sf in first_spark.items()
                  if (cy == ty if row else cx == tx) and sf <= f - (warn - 2)]
        check(bool(warned), f"{name}: shot at frame {f} was sparked {warn - 2}+ frames before")
        check(f > grace, f"{name}: shot at frame {f} leaves time to reach a cell ({grace})")
    return len(seen)


def alive(pb):
    tiles.alive(pb)


def boss(stage):
    pb, _b = tiles.omen(stage)
    watch(pb, NAMES[stage], alive)
    pb.stop(save=False)


def sanctum():
    pb = hexa.h.qualified_sanctum()
    hexa.run(pb, 1000, hexa.OUTSIDE)
    pb.memory[hexa.FORCE] = 0xFF
    hexa.h.clear_to_phase(pb, 1)
    hexa.run(pb, 260, hexa.OUTSIDE)
    hexa.begin(pb, hexa.OUTSIDE)
    pb.memory[hexa.FORCE] = 0xFF
    for _ in range(10):
        if pb.memory[DOOM_STATE] == OMEN:
            break
        hexa.run(pb, 1, hexa.IN_LOOP)
    check(pb.memory[DOOM_STATE] == OMEN, "Hexa Dragmar: the Six-fold Breath began")
    watch(pb, "Hexa Dragmar", lambda pb: hexa.run(pb, 1, hexa.IN_LOOP))
    pb.stop(save=False)


def sting():
    """A hit costs HP but throws nobody off the cell (no knockback)."""
    pb, _b = tiles.omen(3)
    rect = max(rects(pb), key=lambda r: min(r[2], r[3]) * 8 + max(r[2], r[3]))
    for _ in range(300):                       # hold still until a lane's shot flies
        stand(pb, rect)
        tiles.alive(pb)
        if scan(pb)[0]:
            break
    x, y = (pb.memory[PL + 9] | pb.memory[PL + 10] << 8), (pb.memory[PL + 11] | pb.memory[PL + 12] << 8)
    pb.memory[PL + 15] = 0
    pb.memory[PL + 2] = hp = max(pb.memory[PL + 2], 8)
    hit = False
    for _ in range(60):
        pb.memory[PL + 15] = 0
        pb.tick()
        # A hit grants i-frames; the Colossus soak (fight_colossus_soak) may
        # cut its one point to a block, so HP alone cannot tell.
        if pb.memory[PL + 15] or pb.memory[PL + 2] < hp:
            hit = True
            for _ in range(12):
                pb.tick()
            break
    nx, ny = (pb.memory[PL + 9] | pb.memory[PL + 10] << 8), (pb.memory[PL + 11] | pb.memory[PL + 12] << 8)
    check(hit, "Frost Wyrm: a hero standing in the lane is hit")
    check((nx, ny) == (x, y), f"Frost Wyrm: the hit leaves the hero where they stood ({x},{y} -> {nx},{ny})")
    pb.stop(save=False)


def easy():
    pb, b = enter_boss(3, keep_open=True, easy=True)
    tiles.alive(pb, 90)
    hp = pb.memory[b + 23]
    for share in (3 / 4, 1 / 2, 1 / 4):
        if pb.memory[b + 14] >= hp * share:
            pb.memory[b + 14] = int(hp * share) - 1
        for _ in range(1500):
            alive(pb)
            if pb.memory[DOOM_STATE] == OMEN:
                break
        if pb.memory[DOOM_STATE] == OMEN:
            break
    check(pb.memory[DOOM_STATE] == OMEN, "Easy Frost Wyrm: an omen")
    n = watch(pb, "Easy Frost Wyrm", alive, warn=36, grace=60)
    check(n <= 4, f"Easy Frost Wyrm: {n} lanes, fewer than Normal's pace allows")
    pb.stop(save=False)


def main():
    only = [int(a) for a in sys.argv[1:]]
    for stage in only or range(9):
        boss(stage)
    if not only:
        sanctum()
        easy()
        sting()
    print(f"[doom-harass] FAIL {len(FAILS)}" if FAILS else
          "[doom-harass] PASS every omen harasses the held cell: warned lanes, one step to dodge")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
