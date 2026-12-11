#!/usr/bin/env python3
"""Live-ROM contract for the Fold Star fractal bloom (#263, spec slice 2).

docs/superpowers/specs/2026-11-27-fractal-tendril-variants.md §3.2-3.5, with
Carmelo's depth call (2026-12-11): Normal N=2 on stages 3-5, N=3 from 6.

For a planted Fold Star at N=3 (stage 9) and N=2 (stage 3) it reads the BG
map every frame and checks:

  * the core snaps to its 8-px cell and holds still while the arms are out;
  * the expanded phase lasts 144 frames at N=3 and 112 at N=2;
  * level k first shows only after every level k-1 cell is hot, and within a
    level the cells go hot from the base out;
  * contraction is reverse order: level 3 is gone before level 2 leaves hot,
    level 2 before level 1;
  * no tendril is drawn on a tile that was not plain floor;
  * N=2 never draws a level-3 cell;
  * afterwards every cell shows the room's own tile again.

Growth sparks (spec §3.3): while a level grows, impact-spark FX (OBJ 33)
flash on the newest cells, at most four at once, each on a cell that is
hot that frame, and none during the hold or the retract.

Then the hit rules: a hero on a hot cell loses one half-heart and gets
i-frames; on a ghost cell nothing happens; at one half-heart the tendril
does not kill. Easy (N=1) keeps the echo sprites and draws no BG cell.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fold_star_depth as D  # noqa: E402
from test_boss_identity import EN, PL, addr  # noqa: E402

BG_ORIGIN_X = addr("_room_bg_origin_x")
BG_ORIGIN_Y = addr("_room_bg_origin_y")
TENDRIL = range(55, 64)             # colossus slots carrying the root art
FLOORS = (1, 19, 20)
GHOST = 55
ENT_FX, SPR_FX_IMPACT, SPARK_TTL = 4, 33, 4
NE = [(1, -1, 1, 1), (2, -2, 1, 2), (3, -3, 1, 3), (2, -4, 2, 1), (1, -5, 2, 2),
      (4, -2, 2, 1), (5, -1, 2, 2), (0, -4, 3, 1), (2, -6, 3, 1), (6, -2, 3, 1),
      (4, 0, 3, 1)]
CELLS = {}
for fx in (1, -1):
    for fy in (1, -1):
        for dx, dy, lvl, step in NE:
            CELLS.setdefault((dx * fx, dy * fy), (lvl, step))

failures = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        failures.append(msg)


def bg_tile(pb, tx, ty):
    mx = (pb.memory[BG_ORIGIN_X] + tx) & 31
    my = (pb.memory[BG_ORIGIN_Y] + ty) & 31
    # Read the tile map (VRAM bank 0) whatever bank the game left selected:
    # a frame can end mid-stamp with VBK=1, and PyBoy's 0x9800 then reads
    # the attribute map (0..2) instead of tiles (#572). The LCD reads both
    # banks regardless, so the screen never shows that.
    vbk = pb.memory[0xFF4F]
    pb.memory[0xFF4F] = 0
    tile = pb.memory[0x9800 + my * 32 + mx]
    pb.memory[0xFF4F] = vbk
    return tile


def star_xy(pb):
    a = EN
    return (pb.memory[a + 3] | (pb.memory[a + 4] << 8),
            pb.memory[a + 7] | (pb.memory[a + 8] << 8))


def put_hero(pb, x, y):
    pb.memory[PL + 9], pb.memory[PL + 10] = x & 0xFF, (x >> 8) & 0xFF
    pb.memory[PL + 11], pb.memory[PL + 12] = y & 0xFF, (y >> 8) & 0xFF


HOME = []


def plant(pb, stage, difficulty, dx=8, dy=4):
    D.clear_entities(pb)
    # Every case starts from the hero's opening spot, so the camera does not
    # scroll between cases.
    if not HOME:
        HOME.append(D.hero_xy(pb))
    put_hero(pb, HOME[0][0] + 56, HOME[0][1] + 48)   # the parking spot
    D.tick(pb, 30)
    pb.memory[D.RS + D.RS_BOSSES] = stage
    pb.memory[D.RS + D.RS_DIFFICULTY] = difficulty
    hx, hy = HOME[0]
    # clock 1 + state 0: the second update opens the expanded phase. The
    # spot sits mid-room so all four arms have floor to grow on.
    D.plant_star(pb, 0, hx + dx, hy + dy, clock=1, state=0)
    return hx, hy


SEEN = {}


def sparks(pb):
    """Live growth sparks as absolute cells. Other effects use the same tile
    (the parked hero's ambient FX, for one), so a spark counts only if its
    timer was at most SPARK_TTL the first frame its slot showed it."""
    out = []
    for i in range(D.MAX_ENTITIES):
        a = EN + i * D.ENTITY_SIZE
        if (pb.memory[a] != ENT_FX or not pb.memory[a + 1] & 1
                or pb.memory[a + 12] != SPR_FX_IMPACT):
            SEEN.pop(i, None)
            continue
        SEEN.setdefault(i, pb.memory[a + 16])
        if SEEN[i] > SPARK_TTL:
            continue
        x = pb.memory[a + 3] | (pb.memory[a + 4] << 8)
        y = pb.memory[a + 7] | (pb.memory[a + 8] << 8)
        out.append(((x + 4) >> 3, (y + 4) >> 3))   # fx_spawn takes cell - 4
    return out


def watch_cycle(pb, n, park):
    """Run one expanded phase; return per-frame {cell: tile} and the run."""
    D.tick(pb, 2)                   # depth assigned, bloom begun
    a = EN
    x0, y0 = star_xy(pb)
    cx, cy = pb.memory[a + D.AI + 2], pb.memory[a + D.AI + 3]
    check(x0 % 8 == 0 and y0 % 8 == 0 and (x0 >> 3, y0 >> 3) == (cx, cy),
          f"N={n}: core snapped to its cell ({x0},{y0}) -> ({cx},{cy})")
    baseline = {}
    frames, moved, stalls = [], False, []
    expanded = 0
    clock = pb.memory[a + D.AI + 1]
    while pb.memory[a + 15] == 1 and expanded < 400:
        now = pb.memory[a + D.AI + 1]
        if expanded and now == clock:
            stalls.append(len(frames))
            D.tick(pb, 1)
            continue
        clock = now
        f = {c: bg_tile(pb, cx + c[0], cy + c[1]) for c in CELLS}
        f["sparks"] = [(x - cx, y - cy) for x, y in sparks(pb)]
        frames.append(f)
        if star_xy(pb) != (x0, y0):
            moved = True
        expanded += 1
        put_hero(pb, *park)
        pb.memory[PL + 2] = pb.memory[PL + 1]
        D.tick(pb, 1)
    after = {c: bg_tile(pb, cx + c[0], cy + c[1]) for c in CELLS}
    print(f"  N={n}: game loop stalled on {len(stalls)} frame(s) at u={stalls}")
    return cx, cy, frames, len(frames), moved, after, stalls


def first(frames, pred):
    for i, f in enumerate(frames):
        if pred(f):
            return i
    return None


def last(frames, pred):
    out = None
    for i, f in enumerate(frames):
        if pred(f):
            out = i
    return out


def hot(t):
    return t in TENDRIL and t != GHOST


def bloom_case(pb, stage, n, total):
    hx, hy = plant(pb, stage, D.NORMAL)
    a = EN
    sx, sy = star_xy(pb)
    cx0, cy0 = (sx + 4) >> 3, (sy + 4) >> 3
    pre = {c: bg_tile(pb, cx0 + c[0], cy0 + c[1]) for c in CELLS}
    park = (hx + 56, hy + 48)
    cx, cy, frames, length, moved, after, stalls = watch_cycle(pb, n, park)
    check(pb.memory[a + D.AI + 5] & 0x40 == 0, f"N={n}: bloom flag cleared on contraction")
    check(length == total, f"N={n}: expanded phase lasts {total} game frames "
          f"(got {length})")
    # The bloom's own paint frames must not drop a frame (u % 4 boundaries).
    check(not stalls,
          f"N={n}: no dropped frame while the arms grow or retract {stalls}")
    check(not moved, f"N={n}: the core holds still while the arms are out")
    drawn = {c for f in frames for c, t in f.items()
             if c != "sparks" and t in TENDRIL}
    bad = sorted(c for c in drawn if pre.get(c) not in FLOORS)
    check(not bad, f"N={n}: tendrils only on plain floor (bad {bad})")
    levels = {}
    for c in drawn:
        levels.setdefault(CELLS[c][0], set()).add(c)
    check(1 in levels and 2 in levels, f"N={n}: levels 1 and 2 drawn ({sorted(levels)})")
    if n == 2:
        check(3 not in levels, "N=2: no level-3 cell is ever drawn")
    else:
        check(3 in levels, "N=3: level-3 cells drawn")
    for lv in range(2, n + 1):
        if lv not in levels or lv - 1 not in levels:
            continue
        prev, cur = levels[lv - 1], levels[lv]
        all_prev_hot = first(frames, lambda f: all(hot(f[c]) for c in prev))
        cur_shows = first(frames, lambda f: any(f[c] in TENDRIL for c in cur))
        check(all_prev_hot is not None and cur_shows is not None
              and cur_shows > all_prev_hot,
              f"N={n}: level {lv} shows (f{cur_shows}) only after level "
              f"{lv - 1} is fully hot (f{all_prev_hot})")
        cur_gone = last(frames, lambda f: any(f[c] in TENDRIL for c in cur))
        prev_leaves = first(frames[all_prev_hot:],
                            lambda f: not all(hot(f[c]) for c in prev))
        prev_leaves = None if prev_leaves is None else prev_leaves + all_prev_hot
        # Arms repaint on staggered frames (arm k on u % 4 == k), so across
        # arms the hand-over may overlap by up to 3 frames.
        check(cur_gone is not None and prev_leaves is not None
              and cur_gone <= prev_leaves + 3,
              f"N={n}: level {lv} is gone (f{cur_gone}) before level {lv - 1} "
              f"leaves hot (f{prev_leaves})")
    # Base out: within level 1 of each arm, step s hot no later than s+1.
    order_ok = True
    for fx in (1, -1):
        for fy in (1, -1):
            arm = [(s * fx, -s * fy) for s in (1, 2, 3)]
            if not all(c in drawn for c in arm):
                continue
            t = [first(frames, lambda f, c=c: hot(f[c])) for c in arm]
            if not (t[0] < t[1] < t[2]):
                order_ok = False
    check(order_ok, f"N={n}: level-1 cells go hot from the base outward")
    spark_case(n, frames)
    stale = sorted(c for c, t in after.items() if t in TENDRIL)
    check(not stale, f"N={n}: every cell shows the room tile again ({stale})")
    return cx, cy


def spark_case(n, frames):
    shown = [i for i, f in enumerate(frames) if f["sparks"]]
    check(bool(shown), f"N={n}: growth sparks show while the levels grow")
    peak = max((len(f["sparks"]) for f in frames), default=0)
    check(peak <= 4, f"N={n}: at most 4 sparks at once (peak {peak})")
    # A spark lives 4 frames from the repaint that made its cell hot, so its
    # cell is still hot the whole time it shows.
    off = sorted({(i, c) for i, f in enumerate(frames) for c in f["sparks"]
                  if c not in CELLS or not hot(f[c])})
    check(not off, f"N={n}: every spark sits on a hot cell ({off[:4]})")
    # The last cell goes hot at the hold, so sparks end 4 frames after it.
    hold = first(frames, lambda f: all(hot(f[c]) for c in CELLS
                                       if CELLS[c][0] <= n and f[c] in TENDRIL)
                 and any(hot(f[c]) for c in CELLS if CELLS[c][0] == n))
    late = [i for i in shown if hold is not None and i > hold + 4]
    check(hold is not None and not late,
          f"N={n}: no spark in the hold or the retract (hold f{hold}, late {late[:4]})")


def hit_case(pb):
    # Stage 9, N=3. Find the frames from the first run's timing: ghost of
    # level 1 at frames 4..27, NE base cell hot from frame 28.
    hx, hy = plant(pb, 8, D.NORMAL)
    D.tick(pb, 2)
    a = EN
    cx, cy = pb.memory[a + D.AI + 2], pb.memory[a + D.AI + 3]
    # Hurt sample (x+8, y+12) on the centre of cell (cx+1, cy-1).
    on_cell = ((cx + 1) * 8 - 4, (cy - 1) * 8 - 9)
    park = (hx + 56, hy + 48)
    hp_max = pb.memory[PL + 1]
    # Ghost: frames 4..27 (one already ticked).
    for f in range(1, 27):
        if f >= 6:
            put_hero(pb, *on_cell)
        else:
            put_hero(pb, *park)
        pb.memory[PL + 2] = hp_max
        pb.memory[PL + 15] = 0
        D.tick(pb, 1)
        if f >= 8 and pb.memory[PL + 2] != hp_max:
            break
    check(pb.memory[PL + 2] == hp_max, "a ghost cell does not hurt")
    # Hot: by frame 40 the base cell is hot.
    while pb.memory[a + 15] == 1 and pb.memory[EN + D.AI + 1] > 144 - 40:
        put_hero(pb, *park)
        pb.memory[PL + 2] = hp_max
        D.tick(pb, 1)
    pb.memory[PL + 15] = 0
    put_hero(pb, *on_cell)
    D.tick(pb, 2)
    check(pb.memory[PL + 2] == hp_max - 1 and pb.memory[PL + 15] > 0,
          f"a hot cell takes one half-heart and gives i-frames "
          f"(hp {pb.memory[PL + 2]}/{hp_max}, iframes {pb.memory[PL + 15]})")
    pb.memory[PL + 2] = 1
    pb.memory[PL + 15] = 0
    D.tick(pb, 2)
    check(pb.memory[PL + 2] == 1, "a tendril never takes the last half-heart")
    put_hero(pb, *park)
    pb.memory[PL + 2] = hp_max
    while pb.memory[a + 15] == 1:
        put_hero(pb, *park)
        D.tick(pb, 1)


def easy_case(pb):
    hx, hy = plant(pb, 8, D.EASY)
    D.tick(pb, 1)
    sx, sy = star_xy(pb)
    cx, cy = (sx + 4) >> 3, (sy + 4) >> 3
    drawn = False
    for _ in range(90):
        put_hero(pb, hx + 56, hy + 48)
        D.tick(pb, 1)
        if any(bg_tile(pb, cx + c[0], cy + c[1]) in TENDRIL for c in CELLS):
            drawn = True
    check(not drawn, "Easy (N=1): no BG tendril cell is drawn")


def main():
    pb = D.start_run()
    try:
        bloom_case(pb, 8, 3, 144)
        bloom_case(pb, 2, 2, 112)
        hit_case(pb)
        easy_case(pb)
        pb.screen.image.save(str(Path("tmp") / "fold_bloom_last.png"))
    finally:
        pb.stop(save=False)
    if failures:
        print(f"FAIL: {len(failures)} check(s)")
        return 1
    print("PASS: Fold Star fractal bloom")
    return 0


if __name__ == "__main__":
    sys.exit(main())
