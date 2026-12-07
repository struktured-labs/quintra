#!/usr/bin/env python3
"""Dungeon Compass d-pad scroll (#436): limits come from knowledge only.

For several knowledge states (fresh start, scattered rooms, every room):
  * the opening view shows both the hero and the ! goal,
  * the d-pad walks the view one cell per press and stops exactly at the
    ROM's limits,
  * those limits equal the bounding box of the drawn (known) nodes, read
    back from the BG tilemap over every reachable view, plus a one-cell
    margin, grown only to include the opening view (already on screen):
    nothing about unexplored rooms or the dungeon edge decides them,
  * at every view the ! is either drawn or marked by a small ! on a free
    tile of the screen edge facing it; a forced off-screen ! is marked on
    each of the four sides,
  * the Riftwild Compass ignores the d-pad, and B still closes the Compass.
Also checks the new code never reads a palette data port (WasmBoy).
"""
import re
import sys

from test_dungeon_tools import ROOT, SCREEN, addr, boot, clear_entities, press

RS = addr("_run_state")
VX, VY = addr("_map_view_vx"), addr("_map_view_vy")
LO_X, HI_X = addr("_map_view_lo_x"), addr("_map_view_hi_x")
LO_Y, HI_Y = addr("_map_view_lo_y"), addr("_map_view_hi_y")
MARK_X, MARK_Y = addr("_map_goal_mark_x"), addr("_map_goal_mark_y")
FRAME_OX, FRAME_OY = addr("_map_frame_ox"), addr("_map_frame_oy")
GOAL, HERE = addr("_map_view_goal"), addr("_map_view_here")
ROOM, MAP = 5, 8
GRID_W = 6
NODE_LO, NODE_HI = 102, 126     # BGT_MAP_BIG_ROOM .. BGT_MAP_BIG_CACHE + 3
SIGIL = 52                      # BGT_MAP_SIGIL, the small !
SOUTH_X = {5, 11, 13, 14}       # row-16 gaps between the SHOP/RIFT/LAW keys
MARGIN = 1
SEEN = (20, 29, 31, 33)         # dungeon_seen, _hi, _xhi, _xxhi
FAIL = []
EDGE_MARKS = []                 # views where the ! was off screen


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def s8(v):
    return v - 256 if v & 0x80 else v


def bg(pb, x, y):
    return pb.memory[0, 0x9800 + y * 32 + x]


def view(pb):
    return s8(pb.memory[VX]), s8(pb.memory[VY])


def limits(pb):
    m = pb.memory
    return s8(m[LO_X]), s8(m[HI_X]), s8(m[LO_Y]), s8(m[HI_Y])


def nodes(pb):
    """Frame cells of every node drawn at the current view."""
    vx, vy = view(pb)
    out = set()
    for gy in range(2, 15, 3):
        for gx in range(1, 17, 3):
            if NODE_LO <= bg(pb, gx, gy) <= NODE_HI:
                out.add((vx + (gx - 1) // 3, vy + (gy - 2) // 3))
    return out


def goal_frame(pb):
    return cell_frame(pb, pb.memory[GOAL])


def cell_frame(pb, g):
    if g >= 30:
        return None
    row, col = divmod(g, GRID_W)
    if row & 1:
        col = GRID_W - 1 - col
    return col + pb.memory[FRAME_OX], row + pb.memory[FRAME_OY]


def check_goal(pb, label):
    gf = goal_frame(pb)
    if gf is None:
        return True
    vx, vy = view(pb)
    on = vx <= gf[0] < vx + 6 and vy <= gf[1] < vy + 5
    mx, my = pb.memory[MARK_X], pb.memory[MARK_Y]
    if on:
        return mx == 0xFF and gf in nodes(pb)
    if mx == 0xFF or bg(pb, mx, my) != SIGIL:
        return False
    EDGE_MARKS.append((label, (vx, vy), (mx, my)))
    # The mark faces the goal, on a tile nothing else uses.
    west, east = gf[0] < vx, gf[0] >= vx + 6
    north, south = gf[1] < vy, gf[1] >= vy + 5
    if west and mx != 0 or east and mx != 18:
        return False
    if north and my != 1:
        return False
    if south and not (west or east) and not (my == 16 and mx in SOUTH_X):
        return False
    if south and (west or east) and my != 15:
        return False
    if not (north or south) and not 2 <= my <= 14:
        return False
    return True


def scroll(pb, button):
    before = view(pb)
    # A scroll redraws the grid with the LCD on (~12 frames); hold the
    # button like a thumb does so the edge lands on a free loop frame.
    press(pb, button, held=4, released=20)
    return view(pb) != before


def explore(pb, label):
    """Visit every reachable view; return (views, known cells, goal ok)."""
    lo_x, hi_x, lo_y, hi_y = limits(pb)
    seen_views, known, goal_ok = set(), set(), True
    # Walk to the north-west corner, then sweep rows.
    for _ in range(12):
        scroll(pb, "left")
        scroll(pb, "up")
    vy = view(pb)[1]
    while True:
        for _ in range(12):
            seen_views.add(view(pb))
            known |= nodes(pb)
            goal_ok &= check_goal(pb, label)
            if not scroll(pb, "right"):
                break
        for _ in range(12):
            if not scroll(pb, "left"):
                break
        if not scroll(pb, "down"):
            break
    xs = [v[0] for v in seen_views]
    ys = [v[1] for v in seen_views]
    check((min(xs), max(xs), min(ys), max(ys)) == (lo_x, hi_x, lo_y, hi_y),
          f"{label}: d-pad stops exactly at the limits "
          f"x {min(xs)}..{max(xs)} y {min(ys)}..{max(ys)} vs ROM {lo_x}..{hi_x} {lo_y}..{hi_y}")
    check(len(seen_views) == (hi_x - lo_x + 1) * (hi_y - lo_y + 1),
          f"{label}: every view in the limits is reachable ({len(seen_views)})")
    return known, goal_ok


def expected(known, opening):
    """Known box plus margin, grown to include the opening view (which is
    on screen anyway, so it reveals nothing)."""
    def axis(k0, k1, w, v):
        a, b = k0 - MARGIN, k1 + MARGIN - (w - 1)
        return (min(a, b, v), max(a, b, v))
    xs = [c[0] for c in known]
    ys = [c[1] for c in known]
    return (axis(min(xs), max(xs), 6, opening[0])
            + axis(min(ys), max(ys), 5, opening[1]))


def open_map(pb, label):
    for _ in range(5):
        press(pb, "select")
        for _ in range(60):
            if pb.memory[SCREEN] == MAP:
                break
            pb.tick()
        if pb.memory[SCREEN] == MAP:
            break
        pb.tick(30)
    pb.tick(10)
    check(pb.memory[SCREEN] == MAP, f"{label}: Compass opens")


def close_map(pb, label):
    press(pb, "b")
    for _ in range(90):
        if pb.memory[SCREEN] == ROOM:
            break
        pb.tick()
    check(pb.memory[SCREEN] == ROOM, f"{label}: B closes the Compass")
    pb.tick(60)


def scenario(pb, label, seen=None):
    if seen is not None:
        for off, v in zip(SEEN, seen):
            pb.memory[RS + off] = v
    clear_entities(pb)
    open_map(pb, label)
    vx, vy = view(pb)
    gf = goal_frame(pb)
    opening = nodes(pb)
    check(gf is None or (vx <= gf[0] < vx + 6 and vy <= gf[1] < vy + 5),
          f"{label}: the opening view shows the ! (goal {gf}, view {vx},{vy})")
    hf = cell_frame(pb, pb.memory[HERE])
    check(hf is not None and hf in opening,
          f"{label}: the opening view shows the hero (cell {hf}, view {vx},{vy})")
    pb.screen.image.save(ROOT / f"tmp/map_scroll_{label.replace(' ', '_')}_open.png")
    known, goal_ok = explore(pb, label)
    check(goal_ok, f"{label}: the ! is drawn or edge-marked at every view")
    want = expected(known, (vx, vy))
    check(limits(pb) == want,
          f"{label}: limits {limits(pb)} = known box +{MARGIN} {want} ({len(known)} known)")
    close_map(pb, label)


def edge_marks(pb):
    """The mark itself: widen the limits in RAM and scroll the ! off each side."""
    label = "edge mark"
    clear_entities(pb)
    open_map(pb, label)
    gf = goal_frame(pb)
    check(gf is not None, f"{label}: dungeon has a ! goal")
    if gf is None:
        close_map(pb, label)
        return
    m = pb.memory
    m[LO_X], m[HI_X], m[LO_Y], m[HI_Y] = 0xF0, 0x10, 0xF0, 0x10
    # Scrolling east leaves the ! behind to the west, so its mark is on the
    # west edge (column 0); likewise for the other three directions.
    for button, axis, side, want in (("right", 0, 1, (0, None)),
                                     ("left", 0, -1, (18, None)),
                                     ("down", 1, 1, (None, 1)),
                                     ("up", 1, -1, (None, 16))):
        # (check_goal also requires a free tile: row 16 only in the key gaps.)
        # Recentre on the !, then walk until it leaves the window.
        while view(pb)[0] > gf[0] - 2 and scroll(pb, "left"):
            pass
        while view(pb)[0] < gf[0] - 2 and scroll(pb, "right"):
            pass
        while view(pb)[1] > gf[1] - 2 and scroll(pb, "up"):
            pass
        while view(pb)[1] < gf[1] - 2 and scroll(pb, "down"):
            pass
        size = 6 if axis == 0 else 5
        for _ in range(8):
            v = view(pb)[axis]
            if (side > 0 and v > gf[axis]) or (side < 0 and v + size <= gf[axis]):
                break
            scroll(pb, button)
        mx, my = m[MARK_X], m[MARK_Y]
        ok = check_goal(pb, label) and (want[0] is None or mx == want[0]) \
            and (want[1] is None or my == want[1])
        check(ok, f"{label}: ! scrolled off ({button}) marked at ({mx},{my}) view {view(pb)}")
    pb.screen.image.save(ROOT / "tmp/map_scroll_edge_mark.png")
    close_map(pb, label)


def riftwild_noop(pb):
    """The Riftwild page does not scroll."""
    label = "riftwild"
    pb.memory[RS + 17] = 1
    open_map(pb, label)
    before = (view(pb), [bg(pb, x, y) for y in range(18) for x in range(20)])
    for b in ("left", "right", "up", "down"):
        scroll(pb, b)
    after = (view(pb), [bg(pb, x, y) for y in range(18) for x in range(20)])
    check(before == after, f"{label}: d-pad leaves the Riftwild Compass alone")
    press(pb, "b")
    pb.tick(30)
    pb.memory[RS + 17] = 0


def main():
    (ROOT / "tmp").mkdir(exist_ok=True)
    for name in ("src/game/map_view.c",):
        code = re.sub(r"//[^\n]*", "", (ROOT / name).read_text())
        reads = re.findall(r"\b(?:NR\d\d|[BO]CPD)_REG\b(?!\s*=[^=])", code)
        check(not reads, f"{name} never reads an APU or palette data port {reads}")
    pb = boot()
    try:
        scenario(pb, "fresh run")
        scenario(pb, "scattered rooms", (0x21, 0x04, 0x80, 0x10))
        scenario(pb, "far corner only", (0x01, 0x00, 0x00, 0x20))
        scenario(pb, "every room", (0xFF, 0xFF, 0xFF, 0x3F))
        edge_marks(pb)
        riftwild_noop(pb)
    finally:
        pb.stop(save=False)
    check(len(EDGE_MARKS) > 0, f"the off-screen ! edge mark was exercised ({len(EDGE_MARKS)} views)")
    if FAIL:
        print(f"[map-scroll] FAIL {len(FAIL)} check(s)")
        sys.exit(1)
    print("[map-scroll] PASS limits = known box + margin, ! always findable")


if __name__ == "__main__":
    main()
