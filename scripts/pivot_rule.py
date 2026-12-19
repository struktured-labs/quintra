"""The pivot floor's placement rule and its safety checks, shared by
test_pivot_placement.py and test_trap_pivot.py (#1378, #1416, #1421).

rule_sites(pb)      every site trap_pivot_place's sweep and pivot_site_ok
                    accept at the call: the section's 4x4, inside a floor box
                    with a two-tile walkway on one axis and one tile (or two)
                    on the other, 6 wide x 8 tall or 8 wide x 6 tall (#1421)
doors_kept(...)     (a) every pair of doors a 2x2-tile body could travel
                    between before the section is painted, it still can, in
                    both channel orientations
eject_ok(...)       (b) in both turns, every hero spot that was clear before
                    the turn, touches the section and is blocked after it has
                    a clear spot to go: the rotated spot, or one of
                    pivot_eject's four
clear(...)          room_player_position_clear (room_collision.c): the feet
                    probes (y+8, y+15) walkable, the body probes (y, y+7) not
                    a pillar or a block, each at x+2, x+8, x+13. The walkable
                    set is room_tile_walkable's and masked_walkable's ranges,
                    read from the headers, less the Waygear-only gates (wild
                    water, the boulder): dungeon rooms have none.
"""
from __future__ import annotations

import re
from collections import deque
from pathlib import Path

from test_stage_events import PL, addr, world_tile

ROOT = Path(__file__).resolve().parent.parent
TS = addr("_reach_queue") + 642          # trap_state_t (trap_hazards.h)
LARGE = addr("_procgen_current_room_is_large")
EN = addr("_entities")


def _defines() -> dict[str, int]:
    """Integer #defines from the tile headers, names resolved in order."""
    raw = {}
    for header in ("src/render/tiles.h", "src/render/hud.h", "src/render/hexa_bg.h"):
        path = ROOT / header
        if not path.exists():
            continue
        for m in re.finditer(r"^#define\s+([A-Z_][A-Z0-9_]*)\s+([^/\n]+)", path.read_text(), re.M):
            raw[m.group(1)] = m.group(2).strip()
    out: dict[str, int] = {}
    for _ in range(8):
        for name, expr in raw.items():
            if name in out:
                continue
            body = re.sub(r"[A-Z_][A-Z0-9_]*", lambda t: str(out[t.group(0)]) if t.group(0) in out else "?",
                          expr)
            if "?" in body or not re.fullmatch(r"[0-9xXa-fA-FuU()+\-* ]+", body):
                continue
            out[name] = eval(body.replace("u", "").replace("U", ""))  # noqa: S307 (header ints)
    return out


D = _defines()
FLOOR = {D["BGT_FLOOR"], D["BGT_FLOOR2"], D["BGT_FLOOR3"]}
DOOR, PILLAR, FLOOR2 = D["BGT_DOOR"], D["BGT_PILLAR"], D["BGT_FLOOR2"]
RAIL_H, RAIL_V = D["BGT_PIVOT_RAIL_H"], D["BGT_PIVOT_RAIL_V"]


def _walkable(t: int) -> bool:
    """room_tile_walkable (room_world.c) and masked_walkable's magma range."""
    def rng(a, b):
        return D[a] <= t <= D[b]
    return (t in (D["BGT_FLOOR"], D["BGT_DOOR"], D["HUD_COIN"], D["BGT_RUBBLE"],
                  D["BGT_SPIKES"], D["BGT_WILD_FLOWER"])
            or rng("HUD_DIGIT_0", "BGT_FLOOR3")
            or rng("BGT_WHEEL_BALL", "BGT_WHEEL_SHADOW")
            or rng("BGT_SWITCH", "BGT_PATH")
            or rng("BGT_NOTE_0", "BGT_SPAWN_DORMANT")
            or D["HEXA_BG_TILE"] <= t < D["BGT_COLOSSUS_VOID"]
            or rng("BGT_COLOSSUS_VOID", "BGT_COLOSSUS_HORN")
            or rng("BGT_WILD_MUD", "BGT_WILD_SNOW")
            or rng("BGT_MAGMA_GLOW", "BGT_MAGMA_MOLTEN"))


WALK = frozenset(t for t in range(128) if _walkable(t))
BODY_BLOCK = frozenset(D[n] for n in ("BGT_PILLAR", "BGT_BLOCK", "BGT_BLOCK_TR",
                                      "BGT_BLOCK_BL", "BGT_BLOCK_BR"))


def room_tiles(pb):
    m = pb.memory
    w, h = m[TS + 22], m[TS + 23]
    return w, h, [[world_tile(pb, x, y) & 0x7F for x in range(w)] for y in range(h)]


HARD = frozenset((D["BGT_WALL"], D["BGT_PILLAR"], D["BGT_CRYSTAL"]))


def rule_sites(pb, no_slit=True) -> list[tuple[int, int]]:
    """Every (x, y) pivot_site_ok and the sweep's floor box accept: the tall
    6x8 box or the wide 8x6 (#1421), and no one-tile slit between a corner
    post and hard scenery (a wall, pillar or crystal: test_stage_archetypes'
    HARD_SCENERY) just beyond a one-tile side."""
    m = pb.memory
    w, h, t = room_tiles(pb)
    large = m[LARGE]
    walls = [(m[TS + 6 + i], m[TS + 10 + i]) for i in range(m[TS + 5])]
    hx = ((m[PL + 9] | m[PL + 10] << 8) + 8) >> 3
    hy = ((m[PL + 11] | m[PL + 12] << 8) + 12) >> 3
    doors = [(x, y) for y in range(h) for x in range(w)
             if t[y][x] == DOOR or (t[y][x] == PILLAR
                                    and (x in (0, w - 1) or y in (0, h - 1)))]
    bodies = []
    for i in range(32):
        p = EN + i * 28
        if m[p + 1] & 1 and m[p] not in (1, 4):   # not ENT_PROJECTILE / ENT_FX
            bodies.append((m[p + 3] | m[p + 4] << 8, m[p + 7] | m[p + 8] << 8))

    def law(x, y):
        return large and ((3 <= y <= 7 and x >= 19) or (24 <= x <= 28 and y >= 22))

    def ok(x, y, ax, ay):
        """pivot_site_ok with an ax-tile walkway left/right, ay above/below."""
        x0, y0, x1, y1 = x - ax, y - ay, x + 3 + ax, y + 3 + ay
        if x0 < 1 or y0 < 1 or x1 + 1 >= w - 1 or y1 + 1 >= h - 1:
            return False
        if abs(hx - (x + 2)) + abs(hy - (y + 2)) < 10:
            return False
        for wx, wy in walls:
            if abs(wx - x) + abs(wy - y) < 9:
                return False
            if wx + 2 >= x0 and wx <= x1 + 2 and wy + 2 >= y0 and wy <= y1 + 2:
                return False
        if any(t[j][i] not in FLOOR or law(i, j)
               for j in range(y0, y1 + 1) for i in range(x0, x1 + 1)):
            return False
        if no_slit and ax == 1 and any(t[j][i] in HARD for i in (x - 2, x + 5) for j in (y, y + 3)):
            return False
        if no_slit and ay == 1 and any(t[j][i] in HARD for i in (x, x + 3) for j in (y - 2, y + 5)):
            return False
        if any(ex + 16 > x0 * 8 and ex < (x1 + 1) * 8 and ey + 16 > y0 * 8 and ey < (y1 + 1) * 8
               for ex, ey in bodies):
            return False
        return not any(x0 - 3 <= dx <= x1 + 3 and y0 - 3 <= dy <= y1 + 3 for dx, dy in doors)

    return [(x, y) for y in range(h) for x in range(w) if ok(x, y, 1, 2) or ok(x, y, 2, 1)]


def old_rule(t, x, y) -> bool:
    """The 8x8 floor box every site needed before #1421."""
    return all(t[j][i] in FLOOR for j in range(y - 2, y + 6) for i in range(x - 2, x + 6))


def paint(t, x, y, ch):
    """The section at (x, y) in channel ch, as pivot_paint draws it: corner
    posts, a FLOOR2 centre, rails on the closed sides (north and south in
    channel 0, the west-east channel), FLOOR2 on the open ones."""
    t = [row[:] for row in t]
    for i in range(x, x + 4):
        for j in range(y, y + 4):
            t[j][i] = FLOOR2
    for i, j in ((x, y), (x + 3, y), (x, y + 3), (x + 3, y + 3)):
        t[j][i] = PILLAR
    if ch == 0:
        for i in (x + 1, x + 2):
            t[y][i] = t[y + 3][i] = RAIL_H
    else:
        for j in (y + 1, y + 2):
            t[j][x] = t[j][x + 3] = RAIL_V
    return t


def _door_groups(t, w, h):
    """Door cells on the border, grouped into door openings."""
    cells = {(x, y) for y in range(h) for x in range(w)
             if t[y][x] == DOOR and (x in (0, w - 1) or y in (0, h - 1))}
    groups, seen = [], set()
    for c in sorted(cells):
        if c in seen:
            continue
        g, q = [], [c]
        seen.add(c)
        while q:
            x, y = q.pop()
            g.append((x, y))
            for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if n in cells and n not in seen:
                    seen.add(n)
                    q.append(n)
        groups.append(g)
    return groups


def _linked(t, w, h, groups):
    """The pairs of door openings a 2x2-tile body can travel between."""
    def fits(x, y):
        return 0 <= x < w - 1 and 0 <= y < h - 1 and all(
            t[j][i] in WALK for j in (y, y + 1) for i in (x, x + 1))
    comp, n = {}, 0
    for y in range(h - 1):
        for x in range(w - 1):
            if (x, y) in comp or not fits(x, y):
                continue
            n += 1
            comp[(x, y)] = n
            q = deque([(x, y)])
            while q:
                cx, cy = q.popleft()
                for nb in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if nb not in comp and fits(*nb):
                        comp[nb] = n
                        q.append(nb)
    ids = [{comp[(bx, by)] for gx, gy in g for bx in (gx - 1, gx) for by in (gy - 1, gy)
            if (bx, by) in comp} for g in groups]
    return {(a, b) for a in range(len(ids)) for b in range(a + 1, len(ids)) if ids[a] & ids[b]}


def doors_kept(t, w, h, x, y):
    """(a): returns (pairs linked before, the pairs either channel cuts)."""
    groups = _door_groups(t, w, h)
    before = _linked(t, w, h, groups)
    cut = set()
    for ch in (0, 1):
        cut |= before - _linked(paint(t, x, y, ch), w, h, groups)
    return before, cut


def clear(t, w, h, x, y) -> bool:
    """room_player_position_clear for a hero at pixel (x, y)."""
    if x < 0 or y < 0 or x > w * 8 - 16 or y > h * 8 - 16:
        return False
    cols = {(x + 2) >> 3, (x + 8) >> 3, (x + 13) >> 3}
    if any(t[(y + dy) >> 3][c] not in WALK for dy in (8, 15) for c in cols):
        return False
    return not any(t[(y + dy) >> 3][c] in BODY_BLOCK for dy in (0, 7) for c in cols)


def eject_ok(t, w, h, x, y):
    """(b): None, or the first (channel, hero spot) the turn leaves stuck.
    pivot_turn moves a hero whose feet (x+2..x+13, y+4..y+15) touch the
    section: the quarter turn about its centre when the body's centre is on
    it, else (or when that spot is blocked) pivot_eject's nearest clear spot
    of four, when the hero's own spot is no longer clear."""
    bx, by = x * 8, y * 8
    for ch in (0, 1):
        old, new = paint(t, x, y, ch), paint(t, x, y, ch ^ 1)
        for py in range(by - 15, by + 32):
            for px in range(bx - 13, bx + 32):
                if not (px + 13 >= bx and px + 2 < bx + 32 and py + 15 >= by and py + 4 < by + 32):
                    continue
                if not clear(old, w, h, px, py) or clear(new, w, h, px, py):
                    continue
                hx, hy = px + 8, py + 10
                if bx <= hx < bx + 32 and by <= hy < by + 32:
                    ox, oy = bx + 16, by + 16
                    if clear(new, w, h, ox - (hy - oy) - 8, oy + (hx - ox) - 10):
                        continue
                spots = ((bx - 14, py), (bx + 32, py), (px, by - 16), (px, by + 32))
                if not any(cx >= 0 and cy >= 0 and clear(new, w, h, cx, cy) for cx, cy in spots):
                    return ch, (px, py)
    return None
