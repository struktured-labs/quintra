#!/usr/bin/env python3
"""No Crown of Thorns rose opens inside a live hazard's reach (#1622).

A hero is spared with their feet on a rose, so every feet point on both
roses must stay out of every hazard's reach for the whole omen:

  - the hedge: serpent_tail_contact lashes a feet point within 7 px of a
    live segment's tile centre (one tile past the segment's own). Withered
    segments regrow through the omen before Act IV, so the omen runs with
    the wither the fight left, not pinned;
  - the crown's body (its hitbox, aabb_overlap_player) against the hero's
    6x6 box;
  - a pollen storm whose grains are still to fall ends with the omen's start.

For each run clock (seed) and each of the five heroes, Crown of Thorns
erupts in Acts II, III and IV with the hero at a seed-chosen spot and part
of the hedge withered. Every frame of each omen, every feet pixel on both
roses is checked against both reaches. Then a hero stands, through a live
omen, on the rose pixel nearest a hazard (i-frames cleared every frame)
and must lose no HP.

A layout with no rose out of reach delays the eruption to the next
constrict (briar_bar_doom_begin); the test reports how often.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_briar_rose_reach.py
"""
import os
import random
import sys

import test_boss_identity as tbi
from test_boss_identity import PL, addr, put16
from test_briar_acts import ACT, POLLEN_T, VISIBLE, TAIL_X, TAIL_Y, WITHER, Fight, clear_shots, g16
from test_briar_bar import CREEP_T, DOOM, FORCE, OMEN, ROSE, ROSE_TX, ROSE_TY, ST_DOOM

TAIL_COUNT = addr("_serpent_tail_count")
HP, IFRAMES, SHIELD = PL + 2, PL + 15, PL + 20
CLOCKS = (0x0101, 0x2345, 0x5A5A, 0x7C11)
HEROES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")


class SeededFight(Fight):
    def __init__(self, clock):
        self.pb, self.boss = tbi.enter_boss(1, keep_open=True, clock=clock)
        self.max = self.pb.memory[self.boss + 23]
        self.hero = None


def live_segments(pb):
    """The (x, y) of every segment serpent_tail_contact walks now."""
    count = pb.memory[VISIBLE]
    if count >= pb.memory[TAIL_COUNT]:
        count = pb.memory[TAIL_COUNT] - 1
    w = pb.memory[WITHER]
    if count >= w:
        count = w - 1
    return [(pb.memory[TAIL_X + i], pb.memory[TAIL_Y + i]) for i in range(1, count + 1)]


def lash_reach(segs, fx, fy):
    for sx, sy in segs:
        if (fx - ((sx & 0xF8) + 4) + 7) & 0xFF < 15 and (fy - ((sy & 0xF8) + 4) + 7) & 0xFF < 15:
            return (sx, sy)
    return None


def crown_box(pb, boss):
    # aabb_overlap_player: the Briar skin is not a large_boss_contact one.
    hb = pb.memory[boss + 25]   # entity_t.hitbox
    return g16(pb, boss + 3), g16(pb, boss + 7), hb >> 4, hb & 15


def crown_reach(pb, boss, fx, fy):
    ex, ey, w, h = crown_box(pb, boss)
    px, py = fx - 8, fy - 12
    return px + 11 > ex and px + 5 < ex + w and py + 15 > ey and py + 9 < ey + h


def rose_feet(pb):
    for k in range(2):
        tx, ty = pb.memory[ROSE_TX + k], pb.memory[ROSE_TY + k]
        for fy in range(ty * 8, (ty + ROSE) * 8):
            for fx in range(tx * 8, (tx + ROSE) * 8):
                yield k, fx, fy


def clearance(pb, boss, fx, fy):
    """Pixels from (fx, fy) to the nearest hazard reach (Chebyshev, rough)."""
    best = 99
    for sx, sy in live_segments(pb) + [(None, None)]:
        if sx is None:
            ex, ey, w, h = crown_box(pb, boss)
            d = max(ex - 2 - fx, fx - (ex + w + 2), ey - 2 - fy, fy - (ey + h + 2))
        else:
            d = max(abs(fx - ((sx & 0xF8) + 4)), abs(fy - ((sy & 0xF8) + 4))) - 7
        best = min(best, d)
    return best


def regrow_near(pb, act):
    """1 if a segment withered at the omen's start, and regrowing before the
    strike, comes within a lash of a rose: the case only counting withered
    segments as live keeps safe."""
    w, vis = pb.memory[WITHER], pb.memory[VISIBLE]
    if act >= 3 or w == 0xFF:
        return 0
    back = [(pb.memory[TAIL_X + i], pb.memory[TAIL_Y + i])
            for i in range(w, min(vis, w + OMEN // 16 + 1))]
    for k in range(2):
        tx, ty = pb.memory[ROSE_TX + k], pb.memory[ROSE_TY + k]
        for sx, sy in back:
            if tx - 1 <= sx >> 3 <= tx + ROSE and ty - 1 <= sy >> 3 <= ty + ROSE:
                return 1
    return 0


def erupt(f, hp, hero_tile, wither):
    """Force Crown of Thorns at the next constrict end. Returns True if the
    omen began, False if it was delayed (no rose out of reach)."""
    pb, boss = f.pb, f.boss
    pb.memory[CREEP_T] = 250
    pb.memory[FORCE] = 1
    pb.memory[boss + 15] = 1
    pb.memory[boss + 10] = 3
    for _ in range(20):
        put16(pb, PL + 9, hero_tile[0] * 8 - 4)
        put16(pb, PL + 11, hero_tile[1] * 8 - 8)
        pb.memory[WITHER] = wither
        f.tick(hp=hp)
        if pb.memory[boss + 15] != 1:
            break
    pb.memory[FORCE] = 0
    return pb.memory[boss + 15] == ST_DOOM and pb.memory[DOOM] == 1


def sweep_omen(f, hp, hero_px):
    """Run the omen out, the hero held at feet pixel hero_px (None: parked
    in a far corner, i-framed). Returns (reach violations, hp lost)."""
    pb, boss = f.pb, f.boss
    bad = {}
    lost = 0
    for _ in range(OMEN * 2):
        if pb.memory[DOOM] != 1:
            break
        if hero_px:
            put16(pb, PL + 9, hero_px[0] - 8)
            put16(pb, PL + 11, hero_px[1] - 12)
            pb.memory[IFRAMES] = 0
            pb.memory[SHIELD] = 0
        else:
            pb.memory[IFRAMES] = 120
        pb.memory[HP] = 10
        segs = live_segments(pb)
        for k, fx, fy in rose_feet(pb):
            seg = lash_reach(segs, fx, fy)
            if seg:
                bad.setdefault(("lash", k), (fx, fy, seg))
            elif crown_reach(pb, boss, fx, fy):
                bad.setdefault(("crown", k), (fx, fy))
        clear_shots(pb, boss)
        pb.memory[boss + 14] = hp
        pb.tick(1, render=False, sound=False)
        if hero_px and pb.memory[DOOM] == 1:
            lost += 10 - pb.memory[HP]
    return bad, lost


def pinned(f, hp, crown, points, wither, hero_tile):
    """Erupt with the crown at `crown` (x, y px) and the trail pinned to
    `points` (index 0 first; visible = len - 1), all held each tick, and
    return the reach violations on the roses chosen (the scene is still in
    the omen: crown held, no growth), then run the omen out."""
    pb, boss = f.pb, f.boss
    pb.memory[CREEP_T] = 250
    pb.memory[FORCE] = 1
    pb.memory[boss + 15] = 1
    pb.memory[boss + 10] = 3
    for _ in range(20):
        # Not on the last tick: the eruption's setup outlasts a frame, and a
        # crown moved under it would not be the one the roses were placed for.
        if pb.memory[boss + 10] > 1:
            put16(pb, boss + 3, crown[0])
            put16(pb, boss + 7, crown[1])
        for i, (x, y) in enumerate(points):
            pb.memory[TAIL_X + i], pb.memory[TAIL_Y + i] = x, y
        pb.memory[VISIBLE] = len(points) - 1
        put16(pb, PL + 9, hero_tile[0] * 8 - 4)
        put16(pb, PL + 11, hero_tile[1] * 8 - 8)
        pb.memory[WITHER] = wither
        f.tick(hp=hp)
        if pb.memory[boss + 15] != 1:
            break
    pb.memory[FORCE] = 0
    if not (pb.memory[boss + 15] == ST_DOOM and pb.memory[DOOM] == 1):
        return None
    bad = {}
    segs = live_segments(pb)
    for k, fx, fy in rose_feet(pb):
        seg = lash_reach(segs, fx, fy)
        if seg:
            bad.setdefault(("lash", k), (fx, fy, seg))
        elif crown_reach(pb, boss, fx, fy):
            bad.setdefault(("crown", k), (fx, fy))
    sweep_omen(f, hp, None)
    f.tick(150, hp=hp)
    return bad


def edges(fails, stats):
    """Layouts the random fights rarely build: the crown a few pixels below a
    rose row (its body reaches 2 px above its hitbox), and the hedge's tip
    two tiles past the segment before it."""
    f = SeededFight(CLOCKS[0])
    pb = f.pb
    try:
        f.hero = (40, 100)
        hp = f.set_act(3)            # Act IV: no regrowth, wither honoured
        f.full_growth(hp)
        f.hero = None
        for cy in (38, 39, 40, 41, 62, 63, 64, 65):
            for cx in (40, 64, 112):
                centre = (cx + 12, cy + 12)
                hero = ((cx + 8) // 8, min((cy + 16) // 8 + 3, 14))
                bad = pinned(f, hp, (cx, cy), [centre, centre], 1, hero)
                stats["edges"] += bad is not None
                for (kind, k), where in (bad or {}).items():
                    fails.append(f"crown at ({cx},{cy}): rose {k} in the {kind}'s reach at {where}")
        for row in (36, 60, 84):
            for x0 in (24, 72):
                crown = (x0 - 12, 100)
                pts = [(x0, row)] + [(x0 + 8 * i, row) for i in range(1, 6)] + [(x0 + 56, row)]
                pts[0] = (crown[0] + 12, crown[1] + 12)
                hero = ((x0 + 56) // 8 + 1, min(row // 8 + 6, 14))
                bad = pinned(f, hp, crown, pts, 0xFF, hero)
                stats["edges"] += bad is not None
                for (kind, k), where in (bad or {}).items():
                    fails.append(f"tip at ({x0 + 56},{row}): rose {k} in the {kind}'s reach at {where}")
    finally:
        pb.stop(save=False)


def fight(clock, hero, rng, fails, stats):
    f = SeededFight(clock)
    pb, boss = f.pb, f.boss
    try:
        pb.memory[PL] = hero
        for act in (1, 2, 3):
            f.hero = (40, 100)
            hp = f.set_act(act)
            f.full_growth(hp)
            f.hero = None
            for trial in range(2):
                spot = (rng.randrange(3, 24), rng.randrange(3, 14))
                # Mostly withered hedges: before Act IV their near segments
                # regrow, one every 16 frames, through the omen.
                wither = rng.choice((0xFF, 1, rng.randrange(2, 16), rng.randrange(8, 40)))
                stats["tries"] += 1
                # A pollen storm still to fall when the omen starts.
                pb.memory[POLLEN_T] = 60
                if not erupt(f, hp, spot, wither):
                    stats["delayed"] += 1
                    f.tick(60, hp=hp)
                    continue
                stats["omens"] += 1
                if pb.memory[POLLEN_T]:
                    fails.append(f"clock {clock:#06x} {HEROES[hero]} act {act + 1}: a pollen storm "
                                 f"runs on into the omen (t {pb.memory[POLLEN_T]})")
                stats["regrow_near"] += regrow_near(pb, act)
                tag = f"clock {clock:#06x} {HEROES[hero]} act {act + 1} hero {spot} wither {wither}"
                if trial == 0:
                    bad, _ = sweep_omen(f, hp, None)
                    for (kind, k), where in bad.items():
                        fails.append(f"{tag}: rose {k} in the {kind}'s reach at {where}")
                else:
                    # Stand on the rose pixel nearest a hazard, live.
                    fx, fy = min(((fx, fy) for _, fx, fy in rose_feet(pb)),
                                 key=lambda p: clearance(pb, boss, *p))
                    bad, lost = sweep_omen(f, hp, (fx, fy))
                    for (kind, k), where in bad.items():
                        fails.append(f"{tag}: rose {k} in the {kind}'s reach at {where}")
                    if lost:
                        fails.append(f"{tag}: a hero standing at feet ({fx},{fy}) on a rose lost {lost}")
                    stats["stood"] += 1
                f.tick(150, hp=hp)
    finally:
        pb.stop(save=False)


def main():
    fails, stats = [], {"tries": 0, "omens": 0, "delayed": 0, "stood": 0, "regrow_near": 0, "edges": 0}
    edges(fails, stats)
    if os.environ.get("ROSE_EDGES_ONLY"):
        print(f"[briar-rose-reach] edges: {len(fails)} failures; {stats}")
        for line in fails[:12]:
            print(f"[briar-rose-reach] FAIL {line}")
        return 1 if fails else 0
    for ci, clock in enumerate(CLOCKS):
        for hero in range(len(HEROES)):
            fight(clock, hero, random.Random(ci * 16 + hero), fails, stats)
    if fails:
        for line in fails[:20]:
            print(f"[briar-rose-reach] FAIL {line}")
        print(f"[briar-rose-reach] {len(fails)} failures; {stats}")
        return 1
    assert stats["omens"] >= stats["tries"] * 3 // 4, f"too many eruptions delayed: {stats}"
    assert stats["stood"] >= len(CLOCKS) * len(HEROES), f"too few live stands: {stats}"
    assert stats["edges"] >= 24, f"too few edge layouts erupted: {stats}"
    print(f"[briar-rose-reach] PASS {stats['omens']} omens over {len(CLOCKS)} clocks x 5 heroes: "
          f"no rose feet pixel in a lash or the crown's reach on any omen frame; "
          f"{stats['stood']} heroes stood on the nearest-to-hazard pixel unhurt; "
          f"{stats['edges']} pinned edge layouts (crown top, hedge tip) clear; "
          f"{stats['delayed']} of {stats['tries']} eruptions waited for a clear patch")
    return 0


if __name__ == "__main__":
    sys.exit(main())
