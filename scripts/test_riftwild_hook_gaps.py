#!/usr/bin/env python3
"""Hook-gated Riftwild gaps are big, and every required route stays open (#1267).

Playtest: "the hazards the hookshot helps avoid should be way more
exaggerated and harder to reach; the black holes should be bigger or more
connected." Sinkholes (BGT_WILD_HOLE) and chasm gates (BGT_GATE_CHASM) are
walkable only with the Rift Hook or as Corvin (WAYGEAR_TILE_PASSABLE), so a
wider pit never makes a crossing harder with the verb, only impossible to
walk round without it.

Boots into the Riftwild (test_riftwild_secrets.enter) and visits FIELDS
(the ordinary fields, then the Hook grove's field 32) in two regions. In
each, flood fills of the 31x31 world map:

  required routes, on foot, a hero-sized 2x2 body (strict): every edge-mouth
  tile on the border and every portal but a den's island stair (gated by
  design, test_riftwild_dens) is reachable from the trail;
  hook gates, on foot, any single walkable tile (permissive), then with
  HOLE and GATE_CHASM passable:
    * a CHASM field secret: its whole 5x5 pit is sinkhole but the centre
      stone (a two-tile gap every side), the stone unreachable on foot and
      reachable with the Hook;
    * field 32's grove: its mouth is a 5x2 GATE_CHASM band (rows 6-7,
      columns 13-17), the grove (15, 4) unreachable on foot and reachable
      with the Hook;
  pit size: in the sinkhole climates (fields 12-17, 24-35 visited) the largest
  4-connected sinkhole field holds at least MIN_PIT tiles in every field
  (a set piece stamped later may cut one), and MEDIAN_PIT at the median.

The SCAR den's three-tile moat is checked in test_riftwild_dens.

    uv run --with "pyboy==2.7.0" python scripts/test_riftwild_hook_gaps.py
"""
from __future__ import annotations

import sys
from collections import deque

from pyboy import PyBoy

import test_riftwild_secrets as S
from test_riftwild_dens import (
    RS, RS_WMODE, ROM, WALKABLE, WIDE, calm, teleport_field, wide_tile,
)

PATH, PORTAL, HOLE, GATE_CHASM, RUBBLE = 36, 34, 108, 102, 23
DUNGEON_WALL = 2
FOOT = WALKABLE | {RUBBLE}
HOOK = FOOT | {HOLE, GATE_CHASM}
PIT_FIELDS = set(range(12, 18)) | set(range(24, 36))
MIN_PIT, MEDIAN_PIT = 20, 36   # main f2f09027: min 1, median 24; #1267: 24, 42
GROVE_FIELD, GROVE = 32, (15, 4)
DEN_STAIR = (24, 22)   # RIFT_DEN_TELL: a den's island stair is gated by design
REGIONS = (0, 1)
# The ordinary fields, as test_riftwild_secrets surveys them: several
# fixtures refuse the dev teleport (the vault stair) or take the harness into
# a dungeon (the gates). Then field 32, the one fixture with a hook gate,
# last, so a fixture's side effects reach no other field.
FIELDS = sorted(set(range(36)) - S.FIXTURES) + [GROVE_FIELD]


def grid(pb) -> list[list[int]]:
    return [[wide_tile(pb, x, y) for x in range(WIDE)] for y in range(WIDE)]


def flood(g, ok, body=1, start=(9, 12)):
    """Cells reachable from start. body 2: a 2x2 block of ok tiles must fit
    at every step (the hero's 16x16), recorded as all four of its cells."""
    def fits(x, y):
        return all(0 <= x + i < WIDE and 0 <= y + j < WIDE and g[y + j][x + i] in ok
                   for i in range(body) for j in range(body))
    if not fits(*start):
        return set()
    seen, q = {start}, deque([start])
    while q:
        x, y = q.popleft()
        for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if n not in seen and fits(*n):
                seen.add(n)
                q.append(n)
    if body == 1:
        return seen
    return {(x + i, y + j) for x, y in seen for i in range(body) for j in range(body)}


def largest_pit(g) -> int:
    seen, best = set(), 0
    for y in range(WIDE):
        for x in range(WIDE):
            if g[y][x] != HOLE or (x, y) in seen:
                continue
            n, q = 0, deque([(x, y)])
            seen.add((x, y))
            while q:
                cx, cy = q.popleft()
                n += 1
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < WIDE and 0 <= ny < WIDE and (nx, ny) not in seen \
                            and g[ny][nx] == HOLE:
                        seen.add((nx, ny))
                        q.append((nx, ny))
            best = max(best, n)
    return best


def check_field(pb, field: int, fails: list, stats: dict) -> None:
    g = grid(pb)
    where = f"region {pb.memory[RS + S.RS_REGION]} field {field}"
    walk = flood(g, FOOT, body=2)
    for y in range(WIDE):
        for x in range(WIDE):
            edge = x in (0, WIDE - 1) or y in (0, WIDE - 1)
            if ((edge and g[y][x] == PATH) or (g[y][x] == PORTAL and (x, y) != DEN_STAIR)) \
                    and (x, y) not in walk:
                fails.append(f"{where}: required {'portal' if g[y][x] == PORTAL else 'mouth'} "
                             f"({x}, {y}) unreachable on foot")
    foot, hook = flood(g, FOOT), flood(g, HOOK)
    here = S.secret_here(pb)
    if here and here[1] == S.CHASM:
        ax, ay = here[2], here[3]
        pit = [(ax + x, ay + y) for x in range(1, 6) for y in range(1, 6) if (x, y) != (3, 3)]
        holes = sum(g[y][x] == HOLE for x, y in pit)
        stats.setdefault("chasm", []).append(holes)
        centre = (ax + 3, ay + 3)
        if holes != len(pit):
            fails.append(f"{where}: chasm secret pit {holes}/{len(pit)} sinkhole (want a 2-tile gap)")
        if centre in foot:
            fails.append(f"{where}: chasm secret stone reachable on foot")
        if centre not in hook:
            fails.append(f"{where}: chasm secret stone unreachable with the Hook")
    if field == GROVE_FIELD and g[7][14] == GATE_CHASM:
        band = sum(g[y][x] == GATE_CHASM for y in (6, 7) for x in range(13, 18))
        stats["grove_band"] = band
        if band != 10:
            fails.append(f"{where}: grove mouth {band}/10 chasm (want a 5x2 band)")
        if GROVE in foot:
            fails.append(f"{where}: Hook grove reachable on foot")
        if GROVE not in hook:
            fails.append(f"{where}: Hook grove unreachable with the Hook")
    if field in PIT_FIELDS:
        pit = largest_pit(g)
        stats.setdefault("pits", {})[(pb.memory[RS + S.RS_REGION], field)] = pit
        if pit < MIN_PIT:
            fails.append(f"{where}: largest sinkhole field {pit} tiles (< {MIN_PIT})")


def main() -> int:
    pb = PyBoy(str(ROM), window="null", cgb=True)
    S.enter(pb)
    fails: list[str] = []
    stats: dict = {}
    for region in REGIONS:
        pb.memory[RS + S.RS_REGION] = region
        for k in range(4):
            pb.memory[RS + S.RS_CAVES + k] = 0
        for field in FIELDS:
            pb.memory[S.PL + 2] = pb.memory[S.PL + 1]   # the harness skips fights
            calm(pb)
            teleport_field(pb, field)
            if pb.memory[RS + RS_WMODE] != 1 or wide_tile(pb, 0, 0) == DUNGEON_WALL:
                fails.append(f"region {region} field {field}: not a Riftwild field "
                             "after the teleport (harness left the world)")
                break
            check_field(pb, field, fails, stats)
    pb.stop(save=False)
    pits = stats.get("pits", {})
    print(f"chasm secrets: {stats.get('chasm')}; grove band: {stats.get('grove_band')}; "
          f"sinkhole fields: min {min(pits.values(), default=0)} "
          f"median {sorted(pits.values())[len(pits) // 2] if pits else 0} over {len(pits)}")
    if pits and sorted(pits.values())[len(pits) // 2] < MEDIAN_PIT:
        fails.append(f"median sinkhole field {sorted(pits.values())[len(pits) // 2]} "
                     f"tiles (< {MEDIAN_PIT})")
    if "chasm" not in stats or "grove_band" not in stats or not pits:
        fails.append("fixture moved: no chasm secret, grove or sinkhole field seen")
    for f in fails:
        print("FAIL", f)
    print("[riftwild-hook-gaps] " + ("PASS" if not fails else f"FAIL ({len(fails)})"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
