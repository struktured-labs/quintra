#!/usr/bin/env python3
"""Live-ROM contract for the Fold Star laser (#263, spec slices 6-7).

docs/superpowers/specs/2026-11-27-fractal-tendril-variants.md §3.9 and §6
(`test_fractal_laser.py`). It reads the BG map every contracted frame and
checks:

  * three consecutive attacks of an N=3 star are diagonal (an X), cardinal
    (a +) and diagonal again; an attack never draws on the other pattern;
  * the ghost cells of the tell are exactly the cells that burn, and both
    stop at the first tile that is not plain floor, at most 12 cells out;
  * the tell lasts at least the table value (30 frames at N=3) and the
    contracted phase with a laser lasts 84 frames;
  * the pips sit at the core's corners for a diagonal attack and at its
    edge midpoints for a cardinal one;
  * the core holds still from the tell to the clear, and every lane cell
    shows the room tile again afterwards;
  * a hero on a burning lane loses one half-heart and gets i-frames; one
    cell off the lane, or on a ghost lane, nothing happens; at one
    half-heart the laser does not kill;
  * N=1 on Normal fires every second contraction (5-cell lanes); Easy N=1
    never fires;
  * a star killed while its lanes burn puts every lane cell back to the
    room tile;
  * with two fractal stars in a room, no star's laser is out while the
    other one blooms or fires, and a laser still fires.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fold_star_depth as D  # noqa: E402
from quintra_vram import vram  # noqa: E402
from test_boss_identity import EN, PL, addr  # noqa: E402

BG_ORIGIN_X = addr("_room_bg_origin_x")
BG_ORIGIN_Y = addr("_room_bg_origin_y")
GHOST = 55                     # BGT_COLOSSUS_VOID, the Mire bud
BEAM = (56, 57, 58, 59)        # Mire veins: horizontal, vertical, two diagonals
LANE_ART = (GHOST,) + BEAM
FLOORS = (1, 19, 20)
FX_PIP = 28                    # SPR_BULLET
LASING, BLOOMING = 0x20, 0x40
DIAG = [(1, -1), (-1, -1), (1, 1), (-1, 1)]
CARD = [(0, -1), (1, 0), (0, 1), (-1, 0)]

failures = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        failures.append(msg)


def bg_tile(pb, tx, ty):
    mx = (pb.memory[BG_ORIGIN_X] + tx) & 31
    my = (pb.memory[BG_ORIGIN_Y] + ty) & 31
    # Bank 0 by name: a frame can end with the game on bank 1 (#1307).
    return vram(pb, 0, 0x9800 + my * 32 + mx)


def ent(slot):
    return EN + slot * D.ENTITY_SIZE


def star_xy(pb, slot=0):
    a = ent(slot)
    return (pb.memory[a + 3] | (pb.memory[a + 4] << 8),
            pb.memory[a + 7] | (pb.memory[a + 8] << 8))


def put_hero(pb, x, y):
    pb.memory[PL + 9], pb.memory[PL + 10] = x & 0xFF, (x >> 8) & 0xFF
    pb.memory[PL + 11], pb.memory[PL + 12] = y & 0xFF, (y >> 8) & 0xFF


HOME = []


def plant(pb, stage, difficulty, dx=8, dy=4, slot=0, clear=True):
    if clear:
        D.clear_entities(pb)
        if not HOME:
            HOME.append(D.hero_xy(pb))
        put_hero(pb, *park_of(*HOME[0], dx, dy))
        D.tick(pb, 30)
        pb.memory[D.RS + D.RS_BOSSES] = stage
        pb.memory[D.RS + D.RS_DIFFICULTY] = difficulty
    hx, hy = HOME[0]
    # clock 1 + state 1: the second update opens a contraction.
    D.plant_star(pb, slot, hx + dx, hy + dy, clock=1, state=1)
    return hx, hy


def park_of(hx, hy, dx=8, dy=4):
    """A parking spot 8 cells right of and 3 below the planted star's cell:
    off both lane patterns and out of the bloom's reach even after the
    star's hunt has moved it a cell."""
    cx, cy = (hx + dx + 4) >> 3, (hy + dy + 4) >> 3
    return ((cx + 8) * 8 - 4, (cy + 3) * 8 - 9)


def lane_cells(dirs, reach):
    return [[(sx * i, sy * i) for i in range(1, reach + 1)] for sx, sy in dirs]


ALL = {c for lane in lane_cells(DIAG + CARD, 12) for c in lane}


def expected_lanes(pre, dirs, reach):
    """Cells each lane should cover: out from the core to the first tile
    that is not plain floor, at most `reach` cells."""
    out = set()
    for lane in lane_cells(dirs, reach):
        for c in lane:
            if pre.get(c) not in FLOORS:
                break
            out.add(c)
    return out


def pips(pb):
    out = set()
    for s in range(1, D.MAX_ENTITIES):
        b = ent(s)
        if pb.memory[b] == D.ENT_FX and pb.memory[b + 1] & D.EF_ACTIVE \
                and pb.memory[b + 12] == FX_PIP:
            out.add((pb.memory[b + 3] | (pb.memory[b + 4] << 8),
                     pb.memory[b + 7] | (pb.memory[b + 8] << 8)))
    return out


def wait_state(pb, state, park, limit=400):
    for _ in range(limit):
        if pb.memory[ent(0) + 15] == state:
            return True
        put_hero(pb, *park)
        D.tick(pb, 1)
    return False


def watch_contraction(pb, park):
    """Run one contracted phase (the star must be in it already). Return
    the per-frame lane tiles keyed by core-relative cell, the core cell, the
    pip sets seen, whether the core moved while lasing, and the length."""
    a = ent(0)
    frames, pip_sets = [], []
    lasing_pos, moved = None, False
    clock = pb.memory[a + D.AI + 1]
    length = 0
    core = None
    while pb.memory[a + 15] == 0 and length < 200:
        now = pb.memory[a + D.AI + 1]
        if length and now == clock:
            D.tick(pb, 1)            # the game loop stalled on this frame
            continue
        clock = now
        x, y = star_xy(pb)
        if pb.memory[a + D.AI + 5] & LASING:
            if lasing_pos is None:
                lasing_pos = (x, y)
                core = (x >> 3, y >> 3)
            elif (x, y) != lasing_pos:
                moved = True
            pip_sets.append({(px - x, py - y) for px, py in pips(pb)})
        if core is not None:
            frames.append({c: bg_tile(pb, core[0] + c[0], core[1] + c[1])
                           for c in ALL})
        length += 1
        put_hero(pb, *park)
        pb.memory[PL + 2] = pb.memory[PL + 1]
        D.tick(pb, 1)
    if core is None:                 # no laser: read around the star
        x, y = star_xy(pb)
        core = (x >> 3, y >> 3)
    after = {c: bg_tile(pb, core[0] + c[0], core[1] + c[1]) for c in ALL}
    return frames, core, pip_sets, moved, length, after


def first(frames, pred):
    for i, f in enumerate(frames):
        if pred(f):
            return i
    return None


def attack_case(pb):
    hx, hy = plant(pb, 8, D.NORMAL)                  # stage 9: N=3
    park = park_of(hx, hy)
    a = ent(0)
    kinds = []
    for attack in range(3):
        check(wait_state(pb, 0, park), f"attack {attack + 1}: star contracts")
        frames, core, pip_sets, moved, length, after = watch_contraction(pb, park)
        # The core hunts before it snaps, so the room tiles around the cell it
        # fired from are read afterwards; the stale check below makes sure no
        # lane art is left in them.
        pre = after
        check(length == 84, f"attack {attack + 1}: the contracted phase with a "
              f"laser lasts 84 frames (got {length})")
        drawn = {c for f in frames for c, t in f.items() if t in LANE_ART}
        burned = {c for f in frames for c, t in f.items() if t in BEAM}
        ghosted = {c for f in frames[:first(frames, lambda f: any(
            t in BEAM for t in f.values())) or 0] for c, t in f.items()
            if t == GHOST}
        diag_cells = {c for lane in lane_cells(DIAG, 12) for c in lane}
        card_cells = {c for lane in lane_cells(CARD, 12) for c in lane}
        if drawn and drawn <= diag_cells:
            kind = "diagonal"
            want = expected_lanes(pre, DIAG, 12)
            want_pips = {(-6, -6), (6, -6), (-6, 6), (6, 6)}
        elif drawn and drawn <= card_cells:
            kind = "cardinal"
            want = expected_lanes(pre, CARD, 12)
            want_pips = {(0, -6), (6, 0), (0, 6), (-6, 0)}
        else:
            kind = "mixed" if drawn else "none"
            want, want_pips = set(), set()
        kinds.append(kind)
        check(kind in ("diagonal", "cardinal"),
              f"attack {attack + 1}: lanes form one pattern ({kind}, "
              f"{len(drawn)} cells)")
        check(burned == want and ghosted == want,
              f"attack {attack + 1} ({kind}): the tell's ghost cells "
              f"({len(ghosted)}) equal the burning cells ({len(burned)}) and "
              f"run to the first non-floor tile ({len(want)})")
        g0 = first(frames, lambda f: any(t == GHOST for t in f.values()))
        h0 = first(frames, lambda f: any(t in BEAM for t in f.values()))
        check(g0 is not None and h0 is not None and h0 - g0 >= 30,
              f"attack {attack + 1}: the tell lasts at least 30 frames "
              f"(ghost f{g0}, beam f{h0})")
        seen = set().union(*pip_sets) if pip_sets else set()
        check(seen == want_pips, f"attack {attack + 1}: pips at {sorted(seen)} "
              f"(want {sorted(want_pips)})")
        check(not moved, f"attack {attack + 1}: the core holds still while lasing")
        stale = sorted(c for c, t in after.items() if t in LANE_ART)
        check(not stale, f"attack {attack + 1}: every lane cell shows the room "
              f"tile again ({stale})")
        check(pb.memory[a + D.AI + 5] & (LASING | 0x10) == 0,
              f"attack {attack + 1}: laser flags clear after the contraction")
    check(kinds == ["diagonal", "cardinal", "diagonal"],
          f"attacks alternate X, +, X ({kinds})")


def hit_case(pb):
    hx, hy = plant(pb, 8, D.NORMAL)
    park = park_of(hx, hy)
    a = ent(0)
    check(wait_state(pb, 0, park), "hit: star contracts")
    hp_max = pb.memory[PL + 1]

    def run_until(u, at):
        # u counts up from 0; ai_data[1] = 83 - u.
        for _ in range(200):
            if pb.memory[a + 15] != 0 or pb.memory[a + D.AI + 1] <= 83 - u:
                return
            put_hero(pb, *at)
            pb.memory[PL + 2] = hp_max
            pb.memory[PL + 15] = 0
            D.tick(pb, 1)

    run_until(26, park)                                # tell has begun
    cx, cy = star_xy(pb)[0] >> 3, star_xy(pb)[1] >> 3

    def on(c):
        # Hurt sample (x+8, y+12) near the centre of cell c.
        return ((cx + c[0]) * 8 - 4, (cy + c[1]) * 8 - 9)

    lane = (2, -2)                                     # NE diagonal, cell 2
    off = (2, -1)                                      # on neither pattern
    # Ghost: the tell runs to u = 54.
    run_until(50, on(lane))
    check(pb.memory[PL + 2] == hp_max, "a ghost lane does not hurt")
    run_until(60, park)                                # every lane burning
    pb.memory[PL + 15] = 0
    put_hero(pb, *on(off))
    D.tick(pb, 2)
    check(pb.memory[PL + 2] == hp_max, "one cell off the lane: no damage")
    pb.memory[PL + 2] = hp_max
    pb.memory[PL + 15] = 0
    put_hero(pb, *on(lane))
    D.tick(pb, 2)
    check(pb.memory[PL + 2] == hp_max - 1 and pb.memory[PL + 15] > 0,
          f"a burning lane takes one half-heart and gives i-frames "
          f"(hp {pb.memory[PL + 2]}/{hp_max}, iframes {pb.memory[PL + 15]})")
    pb.memory[PL + 2] = 1
    pb.memory[PL + 15] = 0
    D.tick(pb, 2)
    check(pb.memory[PL + 2] == 1, "the laser never takes the last half-heart")
    pb.memory[PL + 2] = hp_max
    wait_state(pb, 1, park)


def plant_shot(pb, x, y, damage=60):
    """One player projectile on the star, as test_reaper_animation does."""
    slot = next(ent(i) for i in range(1, D.MAX_ENTITIES)
                if not pb.memory[ent(i) + 1] & D.EF_ACTIVE)
    for j in range(D.ENTITY_SIZE):
        pb.memory[slot + j] = 0
    pb.memory[slot] = 1                              # ENT_PROJECTILE
    pb.memory[slot + 1] = 0x17
    pb.memory[slot + 3], pb.memory[slot + 4] = x & 0xFF, (x >> 8) & 0xFF
    pb.memory[slot + 7], pb.memory[slot + 8] = y & 0xFF, (y >> 8) & 0xFF
    pb.memory[slot + 14] = 1
    pb.memory[slot + 16] = 120
    pb.memory[slot + 25] = 0xEE
    pb.memory[slot + 26] = damage


def kill_case(pb):
    hx, hy = plant(pb, 8, D.NORMAL)
    park = park_of(hx, hy)
    a = ent(0)
    check(wait_state(pb, 0, park), "kill: star contracts")
    for _ in range(200):                             # every lane burning
        if pb.memory[a + D.AI + 1] <= 83 - 60:
            break
        put_hero(pb, *park)
        pb.memory[PL + 2] = pb.memory[PL + 1]
        D.tick(pb, 1)
    sx, sy = star_xy(pb)
    core = (sx >> 3, sy >> 3)
    burning = sum(1 for c in ALL
                  if bg_tile(pb, core[0] + c[0], core[1] + c[1]) in BEAM)
    pb.memory[a + 14] = 1                            # one hit from death
    plant_shot(pb, sx, sy)
    for _ in range(20):
        put_hero(pb, *park)
        pb.memory[PL + 2] = pb.memory[PL + 1]
        D.tick(pb, 1)
        if not pb.memory[a + 1] & D.EF_ACTIVE:
            break
    D.tick(pb, 2)
    dead = not pb.memory[a + 1] & D.EF_ACTIVE
    stale = sorted(c for c in ALL
                   if bg_tile(pb, core[0] + c[0], core[1] + c[1]) in LANE_ART)
    check(burning > 0 and dead and not stale,
          f"a star killed mid-beam leaves no lane drawn ({burning} burning "
          f"before, dead={dead}, stale {stale})")


def base_case(pb, difficulty, label):
    """N=1 (stage 1): two contractions."""
    hx, hy = plant(pb, 0, difficulty)
    park = park_of(hx, hy)
    out = []
    for _ in range(2):
        wait_state(pb, 0, park)
        frames, core, _p, _m, length, after = watch_contraction(pb, park)
        drawn = {c for f in frames for c, t in f.items() if t in LANE_ART}
        reach = max((max(abs(c[0]), abs(c[1])) for c in drawn), default=0)
        out.append((length, len(drawn) > 0, reach))
    return out


def base_cases(pb):
    normal = base_case(pb, D.NORMAL, "Normal")
    check([(r[0], r[1]) for r in normal] == [(60, False), (84, True)],
          f"N=1 Normal: the first contraction hunts (60), the second fires "
          f"(84) {normal}")
    check(normal[1][2] <= 5, f"N=1 lanes reach at most 5 cells ({normal[1][2]})")
    easy = base_case(pb, D.EASY, "Easy")
    check([(r[0], r[1]) for r in easy] == [(60, False), (60, False)],
          f"Easy N=1: no laser {easy}")


def pair_case(pb):
    hx, hy = plant(pb, 8, D.NORMAL, dx=-24, dy=4)
    # The second star comes 40 updates later; the room cap makes it N=2.
    park = park_of(hx, hy, -24, 4)
    for _ in range(40):
        put_hero(pb, *park)
        D.tick(pb, 1)
    plant(pb, 8, D.NORMAL, dx=40, dy=4, slot=1, clear=False)
    clash, fired = 0, set()
    for _ in range(1200):
        put_hero(pb, *park)
        pb.memory[PL + 2] = pb.memory[PL + 1]
        D.tick(pb, 1)
        b0 = pb.memory[ent(0) + D.AI + 5]
        b1 = pb.memory[ent(1) + D.AI + 5]
        if (b0 & LASING and b1 & (LASING | BLOOMING)) \
                or (b1 & LASING and b0 & (LASING | BLOOMING)):
            clash += 1
        if b0 & LASING:
            fired.add(0)
        if b1 & LASING:
            fired.add(1)
    depths = ((pb.memory[ent(0) + D.AI + 5] >> 1) & 3,
              (pb.memory[ent(1) + D.AI + 5] >> 1) & 3)
    check(depths == (3, 2), f"pair: depths {depths} (want (3, 2))")
    check(clash == 0, f"pair: one map effect at a time ({clash} clashing frames)")
    check(fired, f"pair: a laser still fires with two stars ({sorted(fired)})")


def main():
    pb = D.start_run()
    try:
        attack_case(pb)
        hit_case(pb)
        kill_case(pb)
        base_cases(pb)
        pair_case(pb)
        pb.screen.image.save(str(Path("tmp") / "fold_laser_last.png"))
    finally:
        pb.stop(save=False)
    if failures:
        print(f"FAIL: {len(failures)} check(s)")
        return 1
    print("PASS: Fold Star laser")
    return 0


if __name__ == "__main__":
    sys.exit(main())
