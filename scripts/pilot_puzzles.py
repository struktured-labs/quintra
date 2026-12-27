"""Trial puzzle steps for the PyBoy pilot (#1061, #1068).

A locked Trial room keeps its doors shut until its puzzle is solved, and the
pilot (run_pyboy_checkpoints.py) had no puzzle logic: it pushed on the shut
doors or chased a penned inmate for the rest of the task. This module plans
one controller beat for the three locked kinds:

  Prism Toggle   a cheapest-path search over (cell, raised gates): steps
                 through the barrier set that is down, strikes on a prism orb
                 (this kit's own shot or claw, see kit()) to flip both sets,
                 until the hero stands on the gold seal. Checked against the
                 Rust reference model (prism-dump) in test_pilot_puzzles.py.
  Rune Sequence  step on the note plates in pitch order, rising or falling.
                 The direction is a player's guess: rising first, and the
                 first wrong plate (it stays dark) teaches falling.
  Sun Lattice    turn every Helio Vane to its solved angle (a strike turns
                 it 45 degrees) after shattering the blocking crystal.

The puzzle state is public room state read from WRAM (read_puzzle, used by
QuintraPyBoyEnv.observe). Every plan is closed-loop: each beat re-reads the
state, so a missed or doubled strike only changes the next plan.

Cell (x, y) is the pilot's grid pose px = 8x - 2, py = 8y - 8 (cell_open in
run_pyboy_checkpoints). From it the cart's trigger tile, (px + 8) >> 3 and
(py + 12) >> 3 (prism_tick, puzzle_update_player), is exactly tile (x, y),
and a one-cell step only crosses the trigger tiles of its two end cells.
"""
from __future__ import annotations

import heapq
from collections import deque

PUZZLE_RUNE, PUZZLE_SUN, PUZZLE_PRISM = 2, 5, 6
PUZZLE_KINDS = (PUZZLE_RUNE, PUZZLE_SUN, PUZZLE_PRISM)

# prism_toggle.h
PRISM_X0, PRISM_Y0, PRISM_W, PRISM_H = 3, 4, 24, 22
CLASS_NONE = 0
KIND_GATE, KIND_ORB, KIND_GOAL = 1, 2, 3     # PRISM_KIND, bits 0-1
# render/tiles.h
BGT_FLOOR2, BGT_PILLAR, BGT_CRYSTAL = 19, 21, 22
# sun_lattice.h
SL_MAX_FIX, SLK_VANE = 20, 2


def sl_next_ang(a: int) -> int:
    """SL_NEXT_ANG: one strike turns a vane '|' -> '/' -> '-' -> '\\'."""
    return a + 2 if a < 2 else 3 - a


def vane_turns(ang: int, solved: int) -> int:
    """Strikes that bring a vane from ``ang`` to ``solved`` (0..3)."""
    for n in range(4):
        if ang == solved:
            return n
        ang = sl_next_ang(ang)
    return 0


# The WRAM symbols read_puzzle needs (QuintraPyBoyEnv loads them).
PUZZLE_SYMBOLS = (
    "_room_puzzle_kind", "_room_puzzle_locked",
    "_prism_class", "_prism_raised", "_prism_flips", "_prism_inmate_idx",
    "_room_rune_count", "_room_rune_x", "_room_rune_y", "_room_rune_pitch",
    "_room_rune_lit_mask",
    "_sl_n", "_sl_x", "_sl_y", "_sl_kind", "_sl_ang", "_sl_solved_ang",
    "_sl_crystal_x", "_sl_crystal_y",
)


def read_puzzle(mem, addrs: dict) -> dict:
    """The room's puzzle state, as public as the tiles that draw it."""
    a = addrs
    if "_room_puzzle_kind" not in a:
        return {"kind": 0, "locked": 0}
    kind = mem[a["_room_puzzle_kind"]]
    out: dict = {"kind": kind, "locked": mem[a["_room_puzzle_locked"]]}
    if kind == PUZZLE_PRISM and "_prism_class" in a:
        base = a["_prism_class"]
        # Each logical class in WRAM now covers four physical tiles.
        out["prism_class"] = [
            [mem[base + (y // 2) * (PRISM_W // 2) + x // 2] for x in range(PRISM_W)]
            for y in range(PRISM_H)]
        out["prism_raised"] = mem[a["_prism_raised"]]
        if "_prism_flips" in a:
            out["prism_flips"] = [mem[a["_prism_flips"] + i] for i in range(3)]
        out["prism_inmate"] = mem[a["_prism_inmate_idx"]]
    elif kind == PUZZLE_RUNE and "_room_rune_count" in a:
        n = min(5, mem[a["_room_rune_count"]])
        out["runes"] = [(mem[a["_room_rune_x"] + i], mem[a["_room_rune_y"] + i],
                         mem[a["_room_rune_pitch"] + i]) for i in range(n)]
        out["rune_lit"] = mem[a["_room_rune_lit_mask"]]
    elif kind == PUZZLE_SUN and "_sl_n" in a:
        n = min(SL_MAX_FIX, mem[a["_sl_n"]])
        out["vanes"] = [(mem[a["_sl_x"] + i], mem[a["_sl_y"] + i],
                         mem[a["_sl_ang"] + i], mem[a["_sl_solved_ang"] + i])
                        for i in range(n) if mem[a["_sl_kind"] + i] == SLK_VANE]
        out["sl_crystal"] = (mem[a["_sl_crystal_x"]], mem[a["_sl_crystal_y"]])
    return out


# --------------------------------------------------------------------------
# Grid helpers. The pilot module is imported lazily: run_pyboy_checkpoints
# imports this module for its hook.

def _rp():
    import run_pyboy_checkpoints as rp
    return rp


def _start_cell(obs: dict, room_w: int, room_h: int) -> tuple[int, int]:
    """The pilot's own start cell (route_to_exit / route_to_pickup)."""
    return (max(0, min(room_w - 2, (obs["x"] + 2) // 8)),
            max(0, min(room_h - 2, (obs["y"] + 8) // 8)))


# Where each kit's strike samples tiles, measured on the cart (#1061, the
# probe in the PR): a player shot spawns at (px + 2, py + 2) with a 7 px
# box and tests its centre, so it samples from (px + 6, py + 6) along any of
# eight headings and dies on the first tile that is not walkable. Wolfkin's
# claw (sword_touch_tiles) is a parented 8x8 blade 4 px into the facing
# side, centred 8 px across the heading, four headings only. The blade has
# no wall despawn, but a 50 px strike through a chamber wall never flipped
# the 0BADF00D Rime chamber: model it like a shot, with the pilot's own
# 36 px claw reach (FIRE_RANGES).


def kit(class_id: int) -> dict:
    rp = _rp()
    if class_id == 0:
        return {"pierce": False, "reach": rp.FIRE_RANGES[0], "headings": {
            rp.ACTION_LEFT: (-4, 8), rp.ACTION_RIGHT: (20, 8),
            rp.ACTION_UP: (8, -4), rp.ACTION_DOWN: (8, 20)}}
    reach = rp.FIRE_RANGES[class_id % len(rp.FIRE_RANGES)]
    cardinal = (rp.ACTION_LEFT, rp.ACTION_RIGHT, rp.ACTION_UP, rp.ACTION_DOWN)
    diagonal = tuple(v | h for v in (rp.ACTION_UP, rp.ACTION_DOWN)
                     for h in (rp.ACTION_LEFT, rp.ACTION_RIGHT))
    headings = {h: (6, 6) for h in cardinal + diagonal}
    return {"pierce": False, "reach": reach, "headings": headings}


# px a straight shot really flies, where FIRE_RANGES (a fight's range, body
# included) says a little more: a switch does not come to meet it.
SHOT_REACH = {1: 49, 4: 49}


def prism_kit(class_id: int) -> dict:
    """kit() as a Prism room needs it, reaches measured on the cart (#1881).

    projectile_tail_fan: Sauran's every shot has one more 45 degrees to either
    side, and a diagonal one lives 8 ticks of a straight one's 12. The Sun
    Lattice plans for the same fan in its own way (_grazes): it may turn a
    second vane when nothing else lands; here the nearer switch takes all."""
    k = kit(class_id)
    k["reach"] = SHOT_REACH.get(class_id, k["reach"])
    if class_id == SAURAN:
        k.update(diag=33, fan=True)
    return k


def _unit(heading: int) -> tuple[int, int]:
    rp = _rp()
    dx = 1 if heading & rp.ACTION_RIGHT else -1 if heading & rp.ACTION_LEFT else 0
    dy = 1 if heading & rp.ACTION_DOWN else -1 if heading & rp.ACTION_UP else 0
    return dx, dy


def strike_hits(tiles: list[int], room_w: int, room_h: int, pose: tuple[int, int],
                heading: int, target: tuple[int, int], k: dict) -> bool:
    """Does ``heading``'s strike from pixel pose reach tile ``target``?"""
    return strike_steps(tiles, room_w, room_h, pose, heading, target, k) is not None


def strike_steps(tiles: list[int], room_w: int, room_h: int, pose: tuple[int, int],
                 heading: int, target: tuple[int, int], k: dict) -> int | None:
    """The px an axis that strike flies to tile ``target``, or None."""
    walkable = _rp().WALKABLE
    ox, oy = k["headings"][heading]
    dx, dy = _unit(heading)
    x, y = pose[0] + ox, pose[1] + oy
    # Would the line cross the target tile at all? When it does not, there is
    # nothing to walk (most stances of a planner's search).
    reach = k.get("diag", k["reach"]) if dx and dy else k["reach"]
    near, far = 0, reach
    for at, step, tile in ((x, dx, target[0]), (y, dy, target[1])):
        lo, hi = tile * 8 - at, tile * 8 + 7 - at
        if step == 0:
            if not lo <= 0 <= hi:
                return None
            continue
        if step < 0:
            lo, hi = -hi, -lo
        near, far = max(near, lo), min(far, hi)
    if near > far:
        return None
    for n in range(reach + 1):
        tx, ty = x >> 3, y >> 3
        if (tx, ty) == target:
            return n
        if not (0 <= tx < room_w and 0 <= ty < room_h):
            return None
        if not k["pierce"] and tiles[ty * room_w + tx] not in walkable:
            return None
        x, y = x + dx, y + dy
    return None


FAN_TIE = 5   # px: one tick's flight, inside which either shot may land first


def fan_strikes_first(tiles: list[int], room_w: int, room_h: int,
                      pose: tuple[int, int], heading: int,
                      target: tuple[int, int], switches: dict, k: dict) -> bool:
    """Would a side shot of the fan throw another switch before ``target``?

    The cart takes the first switch struck and ignores the rest for
    PRISM_STRIKE_COOLDOWN, longer than any shot flies. Stage-5 room 88 (#1881):
    aimed past the blue switch at the red one, Sauran's downward side shot
    threw the blue one every time, there and back, for 3,500 frames.
    """
    if not k.get("fan"):
        return False
    steps = strike_steps(tiles, room_w, room_h, pose, heading, target, k)
    if steps is None:
        return False
    walkable = _rp().WALKABLE
    ox, oy = k["headings"][heading]
    for sx, sy in map(_unit, _fan_sides(heading)):
        x, y = pose[0] + ox, pose[1] + oy
        for _ in range(steps + FAN_TIE + 1):
            at = (x >> 3, y >> 3)
            if at in switches:
                if switches[at] != switches[target]:
                    return True
                break
            if not (0 <= at[0] < room_w and 0 <= at[1] < room_h) \
                    or tiles[at[1] * room_w + at[0]] not in walkable:
                break
            x, y = x + sx, y + sy
    return False


ADJUST = 7    # px a strike stance may sit off its cell's grid pose


def grid_pose_open(tiles: list[int], room_w: int, room_h: int,
                   px: int, py: int) -> bool:
    """run_pyboy_checkpoints.pose_open on a prepared grid (no obs copy)."""
    rp = _rp()
    walkable = rp._move["walkable"]
    limit_x, limit_y = room_w * 8, room_h * 8
    for x, y in ((px + 2, py + 8), (px + 13, py + 8),
                 (px + 2, py + 15), (px + 13, py + 15)):
        if not (0 <= x < limit_x and 0 <= y < limit_y) \
                or tiles[(y >> 3) * room_w + (x >> 3)] not in walkable:
            return False
    for y in (py + 8, py + 15):      # #1487: the cart's centre column
        t = tiles[(y >> 3) * room_w + ((px + 8) >> 3)]
        if t not in walkable and t != rp.BGT_PIT:
            return False
    for x, y in ((px + 2, py), (px + 8, py), (px + 13, py),
                 (px + 2, py + 7), (px + 8, py + 7), (px + 13, py + 7)):
        if 0 <= x < limit_x and 0 <= y < limit_y \
                and tiles[(y >> 3) * room_w + (x >> 3)] in rp.FULL_BODY_BLOCKERS:
            return False
    return True


def strike_options(tiles: list[int], room_w: int, room_h: int,
                   cell: tuple[int, int], target: tuple[int, int], k: dict):
    """(heading, pose) strikes on ``target`` from stances near ``cell``.

    A stance is the cell's grid pose moved up to ADJUST px along one axis
    (each pixel of the way an open pose), so the hero walks to the cell and
    then slides into it. Stances whose strike still lands from 2 px further
    along the heading come first: pressing the heading with A moves the hero
    a pixel or two before the strike leaves.
    """
    gx, gy = cell[0] * 8 - 2, cell[1] * 8 - 8
    if abs(target[0] * 8 + 4 - gx - 8) > k["reach"] + 24 \
            or abs(target[1] * 8 + 4 - gy - 8) > k["reach"] + 24:
        return []
    stances = [(gx, gy)]
    for axis in (0, 1):
        for sign in (-1, 1):
            for d in range(1, ADJUST + 1):
                pose = (gx + sign * d, gy) if axis == 0 else (gx, gy + sign * d)
                if not grid_pose_open(tiles, room_w, room_h, *pose):
                    break
                stances.append(pose)
    out = []
    for pose in stances:
        for heading in k["headings"]:
            if strike_hits(tiles, room_w, room_h, pose, heading, target, k):
                dx, dy = _unit(heading)
                drift = (pose[0] + 2 * dx, pose[1] + 2 * dy)
                firm = strike_hits(tiles, room_w, room_h, drift, heading, target, k)
                out.append((0 if firm else 1, abs(pose[0] - gx) + abs(pose[1] - gy),
                            heading, pose))
    out.sort()
    return [(heading, pose) for _, _, heading, pose in out]


def _neighbours(cell):
    x, y = cell
    return ((x, y - 1), (x + 1, y), (x, y + 1), (x - 1, y))


# --------------------------------------------------------------------------
# Prism Toggle

def prism_origin(classes):
    # Retain the origin of pre-expansion pilot recordings.
    return (4, 3) if len(classes) == 11 else (PRISM_X0, PRISM_Y0)


def prism_parts(classes, raised: int, flips=None):
    """A chamber as (gates, switches, goals, raised, flips).

    ``gates`` maps a tile to its gate number and ``switches`` a tile to its
    switch number; ``raised`` is a bitmask of gates, and ``flips[n]`` the
    gates switch n flips. ``flips`` None is a recording from before #1728:
    classes 1 and 2 are the two barrier colours, 3 an orb that swaps them, 4
    the seal, and ``raised`` names the colour that is up.
    """
    ox, oy = prism_origin(classes)
    gates, switches, goals = {}, {}, set()
    for y, row in enumerate(classes):
        for x, c in enumerate(row):
            if not c:
                continue
            at = (ox + x, oy + y)
            if flips is None:
                kind, index = ((KIND_GATE, c - 1) if c <= 2 else
                               (KIND_ORB, 0) if c == 3 else (KIND_GOAL, 0))
            else:
                kind, index = c & 3, (c >> 2) & 7
            if kind == KIND_GATE:
                gates[at] = index
            elif kind == KIND_ORB:
                switches[at] = index
            else:
                goals.add(at)
    if flips is None:
        return gates, switches, goals, 1 << (raised & 1), (3, 0, 0)
    return gates, switches, goals, raised, tuple(flips)


def prism_tiles(tiles: list[int], room_w: int, gates: dict, raised: int) -> list[int]:
    """The collision field with the gates in ``raised`` up."""
    out = list(tiles)
    for (x, y), g in gates.items():
        out[y * room_w + x] = BGT_PILLAR if raised >> g & 1 else BGT_FLOOR2
    return out


# A strike costs more than any detour inside one zone, so the plan spends the
# fewest strikes first and the shortest walk second.
STEP_COST, FLIP_COST = 1, 200


def in_line(cell, orb, k: dict) -> bool:
    """Could any stance at ``cell`` strike the tile ``orb``? A cheap test that
    rules most cells out before strike_options: the tile must lie along one
    of the kit's headings, within its reach."""
    dx, dy = (orb[0] - cell[0]) * 8 + 2, (orb[1] - cell[1]) * 8
    ax, ay = abs(dx), abs(dy)
    if max(ax, ay) > k["reach"] + 40:
        return False
    if ax < 32 or ay < 32:
        return True
    return len(k["headings"]) > 4 and abs(ax - ay) < 40


def prism_plan(tiles: list[int], room_w: int, room_h: int, classes,
               raised: int, start: tuple[int, int], k: dict,
               failed: frozenset = frozenset(), flips=None):
    """Plan with the fewest strikes from (start, raised) to the gold seal.

    Returns (edges, strikes) or None. Edges are ("step", cell) and
    ("strike", (heading, pose, orb)). Each switch flips its own gates
    (``flips``, see prism_parts), so the search runs over (cell, gates up). The
    cart refuses a strike that would raise a gate under the hero, so none is
    planned from a cell the new field shuts. ``failed`` holds (raised,
    cell) strikes that produced no flip.
    """
    rp = _rp()
    entry = raised
    gates, switches, goals, raised, flips = prism_parts(classes, raised, flips)
    failed_here = {cell for r, cell in failed if r == entry}
    # The live field is the cart's own tilemap, whatever it holds. (Before
    # #1728 a gate's rise waited for the hero to step off it, and painting it
    # raised walled the hero in: stage 2 room 30, 1->0->1 forever.)
    fields = {}

    def field(r):
        if r not in fields:
            fields[r] = prism_tiles(tiles, room_w, gates, r)
        return fields[r]

    fields[raised] = list(tiles)
    by_switch: dict = {}
    for orb, n in sorted(switches.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        by_switch.setdefault(n, []).append(orb)
    open_cache: dict = {}

    def open_in(r, cell):
        key = (r, cell)
        if key not in open_cache:
            open_cache[key] = rp.cell_open(field(r), room_w, room_h, *cell)
        return open_cache[key]

    options: dict = {}

    def clear_options(cell, orb):
        key = (cell, orb)
        if key not in options:
            options[key] = strike_options(field(0), room_w, room_h, cell, orb, k)
        return options[key]

    def stance_open(r, cell, pose):
        """The slide from the cell's grid pose to ``pose``, gates included."""
        gx, gy = cell[0] * 8 - 2, cell[1] * 8 - 8
        x0, x1 = sorted((gx, pose[0]))
        y0, y1 = sorted((gy, pose[1]))
        return all(grid_pose_open(field(r), room_w, room_h, x, y)
                   for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)
                   if (x, y) != (gx, gy))

    strike_cache: dict = {}

    def strikes(r, cell):
        """{switch: (heading, pose, orb tile)} a hero at ``cell`` can hit."""
        key = (r, cell)
        if key not in strike_cache:
            found = {}
            if r != raised or cell not in failed_here:
                for n, orbs in by_switch.items():
                    for orb in orbs:
                        if not in_line(cell, orb, k):
                            continue
                        # With every gate down a strike reaches the furthest;
                        # a raised gate can only stop one of those.
                        hit = next((o for o in clear_options(cell, orb)
                                    if strike_hits(field(r), room_w, room_h,
                                                   o[1], o[0], orb, k)
                                    and stance_open(r, cell, o[1])
                                    and not fan_strikes_first(
                                        field(r), room_w, room_h, o[1], o[0],
                                        orb, switches, k)), None)
                        if hit:
                            found[n] = (*hit, orb)
                            break
            strike_cache[key] = found
        return strike_cache[key]

    start_state = (start, raised)
    dist = {start_state: 0}
    parent: dict = {start_state: None}
    heap = [(0, 0, start_state)]
    tie = 0
    while heap:
        d, _, state = heapq.heappop(heap)
        if d > dist[state]:
            continue
        cell, r = state
        if cell in goals and open_in(r, cell):
            edges = []
            while parent[state] is not None:
                state, edge = parent[state]
                edges.extend(reversed(edge))
            edges.reverse()
            return edges, sum(1 for e in edges if e[0] == "strike")
        moves = [((nb, r), STEP_COST, [("step", nb)])
                 for nb in _neighbours(cell) if open_in(r, nb)]
        for sw, hit in strikes(r, cell).items():
            n = r ^ flips[sw]
            if open_in(n, cell):
                moves.append(((cell, n), FLIP_COST, [("strike", hit)]))
        for nxt, cost, edge in moves:
            nd = d + cost
            if nd < dist.get(nxt, 1 << 30):
                dist[nxt] = nd
                parent[nxt] = (state, edge)
                tie += 1
                heapq.heappush(heap, (nd, tie, nxt))
    return None


# --------------------------------------------------------------------------
# Shared executor

# The pilot's beat state for the room it is solving. reset() starts over.
_state: dict = {}
STRIKE_WAIT = 30      # frames to watch for a strike's effect before re-trying


def reset() -> None:
    _state.clear()
    _threat.clear()


def _room_key(obs: dict):
    return (obs.get("room"), obs.get("world_screen"), obs.get("world_mode"))


COMMIT_FRAMES = 150   # a stance that changes nothing this long is given up


def _strike_beat(obs: dict, tiles, room_w: int, room_h: int, cell,
                 target, heading: int, pose, signature, k: dict,
                 elapsed: int, switches=None) -> int:
    """Strike ``target`` along ``heading`` from the stance ``pose``.

    The strike commits: until the puzzle state (``signature``) changes, the
    next beats come back here even when the hero's start cell flips under
    the stance (a stance 1 px over a cell edge re-planned from the next cell
    and walked straight back: an endless 30-34 px shuttle in the 0BADF00D
    Rime chamber). The hero fires as soon as its own pose lands the strike
    (input lag overshoots a 1 px stance), presses once, and waits
    STRIKE_WAIT frames for the puzzle to answer. A stance that answers
    nothing for COMMIT_FRAMES is given up and planned around. With
    ``switches`` it holds a shot that would throw another one first.
    """
    rp = _rp()
    commit = _state.get("commit")
    if commit is None or commit["signature"] != signature:
        commit = {"signature": signature, "cell": cell, "target": target,
                  "heading": heading, "pose": pose, "since": elapsed,
                  "pressed": None}
        _state["commit"] = commit
    if elapsed - commit["since"] >= COMMIT_FRAMES:
        _state.setdefault("failed", set()).add((signature, commit["cell"]))
        _state.pop("commit", None)
        return 0
    if commit["pressed"] is not None and elapsed - commit["pressed"] < STRIKE_WAIT:
        return 0
    here = (obs["x"], obs["y"])
    if strike_hits(tiles, room_w, room_h, here, commit["heading"],
                   commit["target"], k) and not (
            switches and fan_strikes_first(tiles, room_w, room_h, here,
                                           commit["heading"], commit["target"],
                                           switches, k)):
        commit["pressed"] = elapsed
        _state["strikes"] = _state.get("strikes", 0) + 1
        return commit["heading"] | rp.ACTION_A
    dx, dy = commit["pose"][0] - here[0], commit["pose"][1] - here[1]
    if abs(dx) >= abs(dy) and dx:
        return rp.ACTION_RIGHT if dx > 0 else rp.ACTION_LEFT
    if dy:
        return rp.ACTION_DOWN if dy > 0 else rp.ACTION_UP
    return 0


def _committed(signature):
    """The live strike commitment for this puzzle state, if any."""
    commit = _state.get("commit")
    if commit is not None and commit["signature"] == signature:
        return commit
    _state.pop("commit", None)
    return None


def _walk_beat(obs: dict, start, nxt) -> int:
    return _rp().grid_step_action(obs, start, nxt[0] - start[0], nxt[1] - start[1])


def _settle_beat(obs: dict, cell) -> int:
    """Walk onto cell's exact grid pose (the trigger tile is then the cell)."""
    rp = _rp()
    tx, ty = cell[0] * 8 - 2, cell[1] * 8 - 8
    if (obs["x"], obs["y"]) == (tx, ty):
        return 0
    return rp.axis_action(tx - obs["x"], ty - obs["y"])


def _route(tiles, room_w, room_h, start, goals, forbidden=frozenset()):
    """BFS over open cells avoiding ``forbidden``; the path's first cell."""
    rp = _rp()
    queue = deque([start])
    parent = {start: None}
    while queue:
        cur = queue.popleft()
        if cur in goals:
            while parent[cur] is not None and parent[cur] != start:
                cur = parent[cur]
            return cur
        for nb in _neighbours(cur):
            if (nb not in parent and nb not in forbidden
                    and rp.cell_open(tiles, room_w, room_h, *nb)):
                parent[nb] = cur
                queue.append(nb)
    return None


def _strike_cells(tiles, room_w, room_h, target, k, failed=frozenset()):
    """{cell: best (heading, pose)} for every cell that can strike target.

    Only cells within the kit's reach (plus the stance slide and the strike's
    start offset) can hit, and the answer is fixed for a given field, so it
    is computed once per field: a Sun Lattice room asks again every beat.
    """
    key = (tuple(tiles), room_w, room_h, target, failed, repr(sorted(k.items())))
    cache = _state.setdefault("strike_cells", {})
    if key in cache:
        return cache[key]
    if len(cache) > 64:
        cache.clear()
    rp = _rp()
    out = {}
    span = k["reach"] + 8 * 4                # reach + slide + offset, padded
    tx, ty = target
    for y in range(room_h - 1):
        if abs(8 * y - 8 * ty) > span:
            continue
        for x in range(room_w - 1):
            if abs(8 * x - 8 * tx) > span:
                continue
            if (x, y) in failed or not rp.cell_open(tiles, room_w, room_h, x, y):
                continue
            opts = strike_options(tiles, room_w, room_h, (x, y), target, k)
            if opts:
                out[(x, y)] = opts[0]
    cache[key] = out
    return out


def _failed_for(signature) -> frozenset:
    return frozenset(c for s, c in _state.get("failed", ()) if s == signature)


# --------------------------------------------------------------------------
# Per-kind beats

BGT_WALL = 2


def door_guard_field(obs: dict, tiles: list[int], room_w: int,
                     room_h: int) -> list[int]:
    """The collision field with every pose the door guards refuse made solid.

    A step onto a door tile leaves the room (room.c: x <= 0 and so on), and
    while hostiles live _pilot_action's steps_out_door also refuses any step
    toward a door within DOOR_EXIT_MARGIN (12 px) of its edge; door_lip_
    sidestep turns it into a slide along the wall. A plan through that lip
    is a plan the hero cannot walk: Prism room 27 (Easy Corvin s1 Riftwild,
    seed 0xC0FFEE01) planned strikes from poses (8, 64), (6, 64) and
    finally (-2, 58) beside the west door, so LEFT became UP, the next beat
    stepped back DOWN, and the hero shuttled 2 px for 5,000+ frames.

    Door tiles are solid always. Lip cells on a door row or column are solid
    while hostiles live: the room's two outer columns (west, x <= 13 against
    the guard's 12), W-2 (east, x >= W*8-29 against W*8-28), rows 0-2
    (north, y <= 15 against 12) and H-2 (south, y >= H*8-31 against H*8-28),
    as the feet box overlaps them.
    """
    door, hostile = _rp().BGT_DOOR, bool(obs.get("hostiles"))
    out = list(tiles)

    def solid(x: int, y: int) -> None:
        if 0 <= x < room_w and 0 <= y < room_h:
            out[y * room_w + x] = BGT_WALL

    for y in range(room_h):
        if tiles[y * room_w] == door:
            solid(0, y)
            if hostile:
                solid(1, y)
        if tiles[y * room_w + room_w - 1] == door:
            solid(room_w - 1, y)
            if hostile:
                solid(room_w - 2, y)
    for x in range(room_w):
        if tiles[x] == door:
            solid(x, 0)
            if hostile:
                solid(x, 1)
                solid(x, 2)
        if tiles[(room_h - 1) * room_w + x] == door:
            solid(x, room_h - 1)
            if hostile:
                solid(x, room_h - 2)
    return out


def note_wrong_switch(raised: int, flips, switches: dict) -> None:
    """Drop a stance whose strike threw another switch than the one aimed at.

    fan_strikes_first knows Sauran's own fan. Shots the plan does not model
    (the MATES power-up fires beside the hero) can still get there first, and
    the plan from the new state led straight back to the same stance.
    """
    commit = _state.get("commit")
    if (flips is None or commit is None or commit["pressed"] is None
            or commit["signature"][0] != "prism"):
        return
    was = commit["signature"][1]
    aimed = switches.get(commit["target"])
    if raised != was and aimed is not None and raised != was ^ flips[aimed] \
            and any(raised == was ^ f for f in flips):
        _state.setdefault("failed", set()).add((commit["signature"], commit["cell"]))


def prism_beat(obs: dict, puzzle: dict, elapsed: int) -> int | None:
    rp = _rp()
    tiles, room_w, room_h = rp.observation_grid(obs)
    tiles = door_guard_field(obs, tiles, room_w, room_h)
    classes, raised = puzzle["prism_class"], puzzle["prism_raised"]
    flips = puzzle.get("prism_flips")       # None: a recording before #1728
    if flips is None:
        raised &= 1
    elif any(c >> 5 == 1 for row in classes for c in row):
        # prism_prepare is still turning the template's letters ('.', '#',
        # '1') into classes, whose palettes are 2 to 4: no chamber yet.
        return 0
    start = _start_cell(obs, room_w, room_h)
    k = prism_kit(obs.get("class_id", 0))
    signature = ("prism", raised)
    field = tiles
    switches = prism_parts(classes, raised, flips)[1]
    note_wrong_switch(raised, flips, switches)
    commit = _committed(signature)
    if commit is not None:
        return _strike_beat(obs, field, room_w, room_h, commit["cell"],
                            commit["target"], commit["heading"], commit["pose"],
                            signature, k, elapsed, switches)
    failed = frozenset((raised, c) for c in _failed_for(signature))
    world = (tuple(tiles), raised, obs.get("class_id", 0), failed)
    key = (world, start)
    cache = _state.setdefault("plans", {})
    if key not in cache:
        if len(cache) > 256:
            cache.clear()
        plan = prism_plan(tiles, room_w, room_h, classes, raised, start,
                          k, failed, flips)
        cache[key] = plan
        # The rest of the plan is the plan from every cell on its first walk.
        if plan:
            edges, strikes = plan
            for n, (kind, arg) in enumerate(edges, 1):
                if kind != "step":
                    break
                cache[(world, arg)] = (edges[n:], strikes)
    plan = cache[key]
    if plan is None:
        return None
    edges, _ = plan
    if not edges:
        return _settle_beat(obs, start)
    kind, arg = edges[0]
    if kind == "strike":
        heading, pose, target = arg
        return _strike_beat(obs, field, room_w, room_h, start, target, heading,
                            pose, signature, k, elapsed, switches)
    return _walk_beat(obs, start, arg)


RUNE_PRESS_WAIT = 8   # frames on a dark opener before it is the wrong one
RUNE_PRESS_MIN = 3    # frames that make a crossing a press


def _enter_room(obs: dict) -> None:
    key = _room_key(obs)
    if _state.get("room") != key:
        _state.clear()
        _state["room"] = key


def note_rune_press(obs: dict, elapsed: int) -> None:
    """#1688: learn which way the phrase runs from any press, whoever steers.

    With nothing lit, the phrase opens on its lowest or its highest note. An
    opener that is stepped on and stays dark was the wrong one: it cost
    half a heart, and a player heard why. The solver learned that only on
    its own beats, so a note pressed during a fight taught nothing: the
    fight crossed the same wrong plate again (stage-6 room 118, Vespine:
    five penalties in 121 frames), and the solver then opened with it once
    more. Call it every frame; a second call in a frame changes nothing."""
    puzzle = obs.get("puzzle") or {}
    if (puzzle.get("kind") != PUZZLE_RUNE or not puzzle.get("locked")
            or obs.get("world_mode")):
        return
    _enter_room(obs)
    runes, lit = puzzle.get("runes") or [], puzzle.get("rune_lit", 0)
    if len(runes) < 2:
        return
    top = max(pitch for _, _, pitch in runes)
    lit_pitches = {runes[i][2] for i in range(len(runes)) if lit >> i & 1}
    hp, hp_was = obs.get("hp", 0), _state.get("rune_hp", obs.get("hp", 0))
    _state["rune_hp"] = hp
    if lit_pitches:
        if (0 in lit_pitches) != (top in lit_pitches):
            _state["rune_falling"] = top in lit_pitches
            _state["rune_known"] = True
        _state.pop("rune_press", None)
        return
    # The cart's own contact tile (puzzle_update_player), not a grid pose.
    cell = ((obs["x"] + 8) >> 3, (obs["y"] + 12) >> 3)
    on = next((pitch for x, y, pitch in runes if (x, y) == cell), None)
    press = _state.get("rune_press")
    if press is None or press["cell"] != cell:
        left, press = press, None
        # Left dark: a real press if it lasted a few frames or cost HP (a
        # dash crosses a plate in two).
        if left is not None and not left["judged"] and (
                left["hurt"] or hp < hp_was or elapsed - left["since"] >= RUNE_PRESS_MIN):
            _state.update(rune_falling=left["pitch"] == 0, rune_known=True)
        _state.pop("rune_press", None)
        if on in (0, top):
            _state["rune_press"] = dict(cell=cell, pitch=on, since=elapsed,
                                        hurt=hp < hp_was, judged=False)
        return
    press["hurt"] = press["hurt"] or hp < hp_was
    if not press["judged"] and elapsed - press["since"] >= RUNE_PRESS_WAIT:
        press["judged"] = True
        _state.update(rune_falling=press["pitch"] == 0, rune_known=True)


def rune_beat(obs: dict, puzzle: dict, elapsed: int) -> int | None:
    rp = _rp()
    runes, lit = puzzle.get("runes") or [], puzzle.get("rune_lit", 0)
    if not runes:
        return None
    tiles, room_w, room_h = rp.observation_grid(obs)
    start = _start_cell(obs, room_w, room_h)
    n = len(runes)
    order = sorted(range(n), key=lambda i: runes[i][2])
    lit_pitches = {runes[i][2] for i in range(n) if lit >> i & 1}
    if 0 in lit_pitches:
        falling = False
    elif n - 1 in lit_pitches:
        falling = True
    else:
        falling = _state.get("rune_falling", False)
    if falling:
        order.reverse()
    nxt_plate = next((i for i in order if not lit >> i & 1), None)
    if nxt_plate is None:
        return None
    goal = (runes[nxt_plate][0], runes[nxt_plate][1])
    # The cart's own contact tile (puzzle_update_player), not a grid pose:
    # input lag shuttles the hero 71-73 px round a 72 px pose, and an exact
    # match restarted the wrong-note timer every frame (stage 1 room 13,
    # seed 0xDEC13001).
    trigger = ((obs["x"] + 8) >> 3, (obs["y"] + 12) >> 3)
    forbidden = {(runes[i][0], runes[i][1]) for i in range(n)
                 if not lit >> i & 1 and i != nxt_plate}
    if not lit and _state.get("rune_falling") is not None and start in forbidden:
        # Standing on the dark opening plate of the wrong guess: walk off it
        # (it is no longer the next plate, so it reads as forbidden).
        forbidden.discard(start)
    if trigger == goal:
        return 0
    if start == goal:
        return _settle_beat(obs, goal)
    step = _route(tiles, room_w, room_h, start, {goal}, frozenset(forbidden))
    if step is None:
        return None
    beat = _walk_beat(obs, start, step)
    # #1487: the route plans from the pilot's start cell ((x + 2) >> 3) and
    # the plates answer to the cart's contact cell ((x + 8) >> 3), so off
    # the grid pose a step the route calls safe can carry the feet onto a
    # dark plate. Stage-2 rune court, Picsean, seed 0x1: from column 13 the
    # route's Right led to column 14, but rune_guard vetoes Right from x 108
    # (its look-ahead reaches the plate in column 15) while the start cell
    # turns 14 only at x 110. Up or Down, the guard's substitute, flipped
    # with the open side and the hero shuttled 2 px for 2,700 frames. A step
    # the guard refuses is a forbidden cell: route round it instead.
    guard = _rp().rune_guard
    for _ in range(4):
        if guard(obs, beat) == beat:
            break
        forbidden.add(step)
        nxt = _route(tiles, room_w, room_h, start, {goal}, frozenset(forbidden))
        if nxt is None:
            break
        step, beat = nxt, _walk_beat(obs, start, nxt)
    return beat


def rune_trap_cells(obs: dict) -> frozenset:
    """#1178: the plate cells a step must not land on in a locked Rune room.

    puzzle_action hands a threatened room to the fight, and the fight's
    routes, retreats and dodges crossed dark plates: each wrong note resets
    the phrase and costs half a heart (puzzle.c update_sequence), so seed
    0xC0FFEE01's room 21 relit two plates and lost them on the third for
    4,000+ frames until the hero died. A trap is any dark plate that is not
    the next note. With nothing lit, both ends of the scale may open the
    phrase (rising or falling), so neither is a trap until a press has told
    which (#1688: note_rune_press); a lit plate is safe.
    """
    puzzle = obs.get("puzzle") or {}
    if (puzzle.get("kind") != PUZZLE_RUNE or not puzzle.get("locked")
            or obs.get("world_mode")):
        return frozenset()
    runes, lit = puzzle.get("runes") or [], puzzle.get("rune_lit", 0)
    n = len(runes)
    if n < 2:
        return frozenset()
    by_pitch = sorted(range(n), key=lambda i: runes[i][2])
    safe = {i for i in range(n) if lit >> i & 1}
    if not lit:
        if _state.get("rune_known") and _state.get("room") == _room_key(obs):
            safe.add(by_pitch[-1] if _state.get("rune_falling") else by_pitch[0])
        else:
            safe |= {by_pitch[0], by_pitch[-1]}
    else:
        lit_pitch = sorted(runes[i][2] for i in safe)
        rising = lit_pitch[0] == runes[by_pitch[0]][2]
        order = by_pitch if rising else by_pitch[::-1]
        nxt = next((i for i in order if not lit >> i & 1), None)
        if nxt is not None:
            safe.add(nxt)
    return frozenset((runes[i][0], runes[i][1]) for i in range(n)
                     if i not in safe)


SL_DEBOUNCE = 8   # sun_lattice.h: a vane ignores strikes this long after a turn


def _note_vane_turns(puzzle: dict, elapsed: int) -> None:
    """Remember the frame each Helio Vane last turned (#1164)."""
    angles = {(x, y): ang for x, y, ang, _solved in puzzle.get("vanes", [])}
    before = _state.get("sun_angles")
    turned = _state.setdefault("sun_turned", {})
    if before is not None:
        for cell, ang in angles.items():
            if before.get(cell, ang) != ang:
                turned[cell] = elapsed
    _state["sun_angles"] = angles


def _debouncing(target, elapsed: int) -> bool:
    """Is ``target`` a vane still inside its post-turn debounce?

    #1164: spin() (sun_lattice.c) consumes a strike that lands within
    SL_DEBOUNCE frames of the vane's last turn and turns nothing. A vane
    that needs two or three turns got its next press the very beat the
    first turn showed, the shot landed inside the window, and the solver
    then sat out STRIKE_WAIT before pressing again: about 30 frames lost
    per extra turn. Hold the press until the window has passed.
    """
    at = _state.get("sun_turned", {}).get(tuple(target))
    return at is not None and elapsed - at < SL_DEBOUNCE


SUN_MISSES = 3      # dead presses (nothing turned) that rule a stance out
SUN_SIDE_HITS = 2   # presses that turned another vane that rule it out


def _note_collateral(elapsed: int) -> None:
    """Remember a stance whose press turned another vane, not its target.

    The strike model is a 1 px line; the cart's shot is an 8x8 sprite. A
    line that clears a neighbouring vane's corner by a pixel can still clip
    it: in stage-4 room 90 (seed 0x1A2B3C4D) Vespine's down-left strike on
    (3, 12) from cell (9, 6) turned the vane beside it, (8, 6), every time.
    That vane came back to its solved angle every fourth press, and the
    failed set is keyed by the vane signature, so the stance was never
    failed: 59 strikes in 1,200 frames and no turn of the target. A press
    that turns another vane within STRIKE_WAIT while the target holds marks
    (target, cell) for the rest of the room, whatever the signature.
    """
    commit = _state.get("commit")
    if commit is None or commit["pressed"] is None:
        return
    at, target = commit["pressed"], tuple(commit["target"])
    key = (target, tuple(commit["cell"]))
    turned = _state.get("sun_turned", {})
    if turned.get(target, -1) > at:
        return
    # A turn seen on the press's own beat answers an earlier press.
    if any(c != target and at < t <= at + STRIKE_WAIT for c, t in turned.items()):
        if commit.get("judged") != at:
            commit["judged"] = at
            hits = _state.setdefault("sun_side_hits", {})
            hits[key] = hits.get(key, 0) + 1
            if hits[key] >= SUN_SIDE_HITS:
                _state.setdefault("sun_collateral", set()).add(key)
        return
    # A press that turned nothing at all. Whether a stance's shot lands is
    # geometry, not the vanes' angles, so the misses count across puzzle
    # states: in Void room 192 (seed 0x9E3779B9) Vespine's stance (13, 9)
    # spent COMMIT_FRAMES on five dead presses, and again after the next
    # vane turned, 300 frames for one hit. SUN_MISSES dead presses rule the
    # stance out for its target.
    if (elapsed >= at + STRIKE_WAIT and commit.get("judged") != at
            and target in _state.get("sun_angles", {})):   # a vane, not the crystal
        commit["judged"] = at
        misses = _state.setdefault("sun_misses", {})
        misses[key] = misses.get(key, 0) + 1
        if misses[key] >= SUN_MISSES:
            _state.setdefault("sun_collateral", set()).add(key)


def _forget_marks(target) -> None:
    t = tuple(target)
    coll = _state.get("sun_collateral", set())
    _state["sun_collateral"] = {(a, c) for a, c in coll if a != t}
    for name in ("sun_misses", "sun_side_hits"):
        counts = _state.get(name, {})
        _state[name] = {key: n for key, n in counts.items() if key[0] != t}


def _collateral_for(target) -> frozenset:
    return frozenset(c for t, c in _state.get("sun_collateral", ()) if t == tuple(target))


SUN_BLOCKED_FRAMES = 24   # no step closer to a stance this long: unreachable


def _stance_blocked(obs: dict, commit: dict, signature, elapsed: int) -> bool:
    """Give up a stance the hero has stopped approaching (#1164).

    The pilot's grid can call a stance open that the cart will not let the
    hero reach: in Riftwild-after-stage-3 room 65 every stance beside the
    sealed west door sat 5 px past where the hero could walk, and the solver
    pushed into it for the full COMMIT_FRAMES before trying the next cell
    of the same doorway, 1,600 frames without a strike. A stance whose
    distance has not shrunk for SUN_BLOCKED_FRAMES is failed at once, with
    the cells beside it (their stances share the same wall).
    """
    if commit["pressed"] is not None:
        return False
    # Only frames the solver itself drove count: a fight that pulled the
    # hero away (puzzle_action answered None) restarts the clock.
    driven = commit.get("driven")
    commit["driven"] = elapsed
    d = abs(commit["pose"][0] - obs["x"]) + abs(commit["pose"][1] - obs["y"])
    best = commit.get("closest")
    if best is None or d < best[0] or driven is None or elapsed - driven > 2:
        commit["closest"] = (d, elapsed)
        return False
    if d == 0 or elapsed - best[1] < SUN_BLOCKED_FRAMES:
        return False
    cx, cy = commit["cell"]
    failed = _state.setdefault("failed", set())
    for nx in (cx - 1, cx, cx + 1):
        for ny in (cy - 1, cy, cy + 1):
            failed.add((signature, (nx, ny)))
    _state.pop("commit", None)
    return True


def _on_door_lip(obs: dict, pose) -> bool:
    """Would the controller refuse the step that reaches ``pose``?

    With hostiles in the room, run_pyboy_checkpoints' steps_out_door guard
    turns any step toward a door within DOOR_EXIT_MARGIN px of it into a
    sidestep, so a stance on a door lip can never be reached mid-fight.
    """
    rp = _rp()
    probe = {**obs, "x": pose[0], "y": pose[1]}
    return any(rp.steps_out_door(probe, pad) for pad in
               (rp.ACTION_LEFT, rp.ACTION_RIGHT, rp.ACTION_UP, rp.ACTION_DOWN))


def _off_door_lips(obs: dict, cells: dict) -> dict:
    """``cells`` without the stances on a door lip, while hostiles are up (#1164).

    The Sun stances beside an entry door (rooms 65 and 78) sat on the lip:
    the controller swapped every step onto it for a sidestep, the hero
    shuttled between two poses, and the solver held that plan for 1,600
    (room 65) to 2,600 (room 78) frames.
    """
    if not obs.get("hostiles") or obs.get("world_mode"):
        return cells
    lips = _state.setdefault("door_lips", {})
    out = {}
    for cell, (heading, pose) in cells.items():
        if pose not in lips:
            lips[pose] = _on_door_lip(obs, pose)
        if not lips[pose]:
            out[cell] = (heading, pose)
    return out


def _walk_blocked(obs: dict, nxt, elapsed: int) -> bool:
    """A route step the hero has stopped closing on (#1164).

    The stance give-up (_stance_blocked) left the walk unguarded: in room 78
    on seed 0xC0FFEE01 the last vane's stances all sat by the sealed west
    door, and once the nearest were failed the route kept stepping toward
    another doorway cell the cart would not let the hero into, 2,600
    frames without a strike. A step whose distance has not shrunk for
    SUN_BLOCKED_FRAMES is forbidden for the rest of the room.
    """
    walk = _state.get("sun_walk")
    target = (nxt[0] * 8 - 2, nxt[1] * 8 - 8)
    d = abs(target[0] - obs["x"]) + abs(target[1] - obs["y"])
    if (walk is None or walk["nxt"] != nxt or d < walk["closest"]
            or elapsed - walk["driven"] > 2):
        _state["sun_walk"] = {"nxt": nxt, "closest": d, "since": elapsed,
                              "driven": elapsed}
        return False
    walk["driven"] = elapsed
    if elapsed - walk["since"] < SUN_BLOCKED_FRAMES:
        return False
    _state.pop("sun_walk", None)
    return True


def _aim_from_here(obs: dict, tiles, room_w: int, room_h: int, commit: dict,
                   k: dict, vanes=frozenset()) -> None:
    """Swap the committed heading for one that lands from the hero's pose.

    #1164: the solver walked to the planned stance even when the hero
    already stood where another heading reached the target. Only a firm
    line counts: it must still land after the press's 2 px drift.
    """
    here = (obs["x"], obs["y"])
    if strike_hits(tiles, room_w, room_h, here, commit["heading"], commit["target"], k):
        return
    for heading in k["headings"]:
        dx, dy = _unit(heading)
        drift = (here[0] + 2 * dx, here[1] + 2 * dy)   # the press moves it first
        if strike_hits(tiles, room_w, room_h, here, heading, commit["target"], k) \
                and strike_hits(tiles, room_w, room_h, drift, heading, commit["target"], k) \
                and not _grazes((heading, here), commit["target"],
                                set(vanes) - {tuple(commit["target"])},
                                obs.get("class_id", 0), tiles, room_w, room_h, k):
            commit["heading"] = heading
            commit["pose"] = here
            return


SAURAN = 1
FAN_REACH = 48   # projectile.c: the Tail Spike fan ends on one 48 px arc
FAN_SLOP = 4     # px either way the fan check allows for the spike's spawn


def _fan_sides(heading: int) -> list[int]:
    """The two neighbouring dir8 headings of a heading (45 degrees off)."""
    rp = _rp()
    dx, dy = _unit(heading)

    def action(ux, uy):
        sx = (ux > 0) - (ux < 0)
        sy = (uy > 0) - (uy < 0)
        a = 0
        if sx:
            a |= rp.ACTION_RIGHT if sx > 0 else rp.ACTION_LEFT
        if sy:
            a |= rp.ACTION_DOWN if sy > 0 else rp.ACTION_UP
        return a
    return [action(dx - dy, dx + dy), action(dx + dy, dy - dx)]


def _grazes(opt, target, vanes, class_id: int, tiles, room_w: int, room_h: int,
            k: dict) -> int:
    """1 when this strike also turns a vane other than its target (#1164).

    Sauran's Tail Spike fans (projectile_tail_fan): a spike on each
    neighbouring diagonal joins the aimed one. In room 115 those side
    spikes kept turning vanes the solver had already set (143 strikes, 93
    turns, unsolved after 2,400 frames). A stance whose side spikes reach
    another vane ranks behind one whose fan stays clean; it is still used
    when nothing else lands. Every other kit fires one shot.
    """
    if class_id != SAURAN or not vanes:
        return 0
    key = (opt, tuple(target), frozenset(vanes))
    cache = _state.setdefault("grazes", {})
    if key not in cache:
        if len(cache) > 4096:
            cache.clear()
        heading, pose = opt
        side_k = {**k, "reach": FAN_REACH,
                  "headings": {h: k["headings"].get(h, (6, 6)) for h in _fan_sides(heading)}}
        # The spike is an 8x8 sprite sampled at its centre, and its exact
        # spawn point is the cart's, not this model's: allow FAN_SLOP px
        # either way. In room 115 a side spike the 1 px line missed by 4 px
        # turned its vane all the same.
        cache[key] = int(any(
            strike_hits(tiles, room_w, room_h, (pose[0] + sx, pose[1] + sy), h, v, side_k)
            for sx in (-FAN_SLOP, 0, FAN_SLOP) for sy in (-FAN_SLOP, 0, FAN_SLOP)
            for h in side_k["headings"] for v in vanes))
    return cache[key]


def sun_beat(obs: dict, puzzle: dict, elapsed: int) -> int | None:
    rp = _rp()
    tiles, room_w, room_h = rp.observation_grid(obs)
    start = _start_cell(obs, room_w, room_h)
    k = kit(obs.get("class_id", 0))
    if obs.get("class_id", 0) == SAURAN:
        # The Tail Spike ends on a 48 px arc, so a diagonal spike covers
        # about 33 px per axis (projectile_tail_fan's 181/256 trim). Planning at
        # the 52 px combat range picked stances the spike never reached:
        # 128 strikes for 19 turns in room 78 (#1164).
        k = {**k, "reach": FAN_REACH * 181 // 256}
    cx, cy = puzzle.get("sl_crystal", (0xFF, 0xFF))
    crystal = (cx != 0xFF and 0 <= cx < room_w and 0 <= cy < room_h
               and tiles[cy * room_w + cx] == BGT_CRYSTAL)
    targets = [(cx, cy)] if crystal else []
    targets += [(x, y) for x, y, ang, solved in puzzle.get("vanes", [])
                if ang != solved]
    if not targets:
        return 0          # every vane set: the beam dwells, the room opens
    signature = ("sun", tuple(puzzle.get("vanes", [])), crystal)
    _note_vane_turns(puzzle, elapsed)
    _note_collateral(elapsed)
    commit = _committed(signature)
    if commit is not None and tuple(commit["cell"]) in _collateral_for(commit["target"]):
        _state.pop("commit", None)
        commit = None
    if commit is not None and _debouncing(commit["target"], elapsed):
        return 0
    if commit is not None and _stance_blocked(obs, commit, signature, elapsed):
        commit = None
    if commit is not None:
        _aim_from_here(obs, tiles, room_w, room_h, commit, k,
                       {(x, y) for x, y, _a, _s in puzzle.get("vanes", [])})
        return _strike_beat(obs, tiles, room_w, room_h, commit["cell"],
                            commit["target"], commit["heading"], commit["pose"],
                            signature, k, elapsed)
    failed = _failed_for(signature)
    others = {(x, y) for x, y, _ang, _solved in puzzle.get("vanes", [])}
    best = None
    for target in targets:
        marked = _collateral_for(target)
        cells = _off_door_lips(obs, _strike_cells(tiles, room_w, room_h, target, k,
                                                  failed | marked))
        if not cells and marked:
            # Every stance for this vane is marked. A shot a hostile soaked
            # up also reads as a dead press (stage-5 room 88: five guards),
            # so the marks are a preference, not a wall: forget this vane's
            # and plan again rather than leave the room unsolved.
            _forget_marks(target)
            cells = _off_door_lips(obs, _strike_cells(tiles, room_w, room_h, target, k,
                                                      failed))
        for cell, opt in cells.items():
            d = abs(cell[0] - start[0]) + abs(cell[1] - start[1])
            rank = (_grazes(opt, target, others - {tuple(target)}, obs.get("class_id", 0),
                            tiles, room_w, room_h, k), d)
            if best is None or rank < best[0]:
                best = (rank, cell, opt, cells, target)
        if best is not None and crystal:
            break         # the crystal blocks the first run: it goes first
    if best is None:
        return None
    (dirty, _d), cell, (heading, pose), cells, target = best
    others_t = others - {tuple(target)}
    cls = obs.get("class_id", 0)

    def clean(c):
        return not _grazes(cells[c], target, others_t, cls, tiles, room_w, room_h, k)
    # A stance here strikes at once, unless its fan would turn another vane
    # and a clean stance exists (#1164: two vanes undoing each other).
    if start in cells and (dirty or clean(start)):
        if _debouncing(target, elapsed):
            return 0
        heading, pose = cells[start]
        return _strike_beat(obs, tiles, room_w, room_h, start, target, heading,
                            pose, signature, k, elapsed)
    forbid = _state.setdefault("sun_forbid", set())
    goals = {c for c in cells if (dirty or clean(c)) and c not in forbid}
    nxt = _route(tiles, room_w, room_h, start, goals, frozenset(forbid))
    if nxt is None:
        return None
    if _walk_blocked(obs, nxt, elapsed):
        forbid.add(nxt)
        return 0
    return _walk_beat(obs, start, nxt)


THREAT_PX = 40   # a hostile this close is fought first (the ring guards)
THREAT_STEPS = 12  # ...and no further than this many cells on foot
THREAT_HOLD_PX = 16   # once fought, a guard counts out to THREAT_PX + this
_threat: dict = {}


def _reachable(tiles, room_w: int, room_h: int, start) -> dict:
    """Walkable cells from start, each with its walking distance in cells."""
    rp = _rp()
    seen = {start: 0}
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        for nb in _neighbours(cur):
            if nb not in seen and rp.cell_open(tiles, room_w, room_h, *nb):
                seen[nb] = seen[cur] + 1
                queue.append(nb)
    return seen


def shut_fold_star(enemy: dict) -> bool:
    """A Fold Star that cannot take a hit now: expanded, or contracted with
    too little of its window left to strike (fold_open). There is nothing to
    fight in it (#1600). Stage-5 Prism room 125 (0xB0A75EED): three Fold
    Stars of 44-88 HP kept the chamber "threatened" for 2,800+ frames, so the
    solver never had a beat while the fight waited out their windows (about
    31 HP in 2,000 frames) and three heroes stalled locked in the room. The
    solver now works through a shut phase; an open star within reach is
    still fought first."""
    return enemy.get("kind") == _rp().ENEMY_FOLD_STAR and not _rp().fold_open(enemy)


# A shut star this close (box distance, px) still counts: its body hurts in
# both phases, and a contracted one steps toward the hero every 4 frames, so
# beside it the fight's retreat keeps the beat, not the solver's route.
FOLD_TOUCH_PX = 16


def threatened(obs: dict, puzzle: dict) -> bool:
    """A hostile the hero can walk up to is close (the penned inmate of a
    Prism chamber never counts). A guard 39 px away behind the chamber's
    wall is no fight: the combat pilot pushed into that wall for the rest
    of the 0BADF00D Rime task.

    Close means a short walk, not only a short line (#1250). Stage-2 Prism room 30
    (Easy Wolfkin, 0x1A2B3C4D): a guard 40 px off across the chamber wall
    was 21 cells away on foot. Each step up put it inside THREAT_PX and the
    combat pilot walked down; each step down put it outside and the solver
    walked up, for 5,000 frames."""
    rp = _rp()
    inmate = puzzle.get("prism_inmate", 0xFF)
    px, py = obs["x"], obs["y"]
    # Hysteresis: the fight's own steps take the hero back out of the ring.
    # A guard creeping along the 40 px line handed the hero to the fight
    # and back every 2 px (stage-5 room 88: 300 frames at x 85-87, the
    # solver stepping in, the fight stepping out). A guard that was fought
    # last beat still counts out to THREAT_PX + THREAT_HOLD_PX.
    room = _room_key(obs)
    held = _threat.get("room") == room and _threat.get("on")
    radius = THREAT_PX + (THREAT_HOLD_PX if held else 0)
    near = [h for h in obs.get("hostiles", [])
            if h.get("slot") != inmate
            and max(abs(h["x"] - px), abs(h["y"] - py)) <= (
                FOLD_TOUCH_PX if shut_fold_star(h) else radius)]
    _threat.update(room=room, on=False)
    if not near:
        return False
    tiles, room_w, room_h = rp.observation_grid(obs)
    reach = _reachable(tiles, room_w, room_h, _start_cell(obs, room_w, room_h))
    for h in near:
        tx, ty = (h["x"] + 4) >> 3, (h["y"] + 4) >> 3
        steps = [reach[c] for c in ((tx, ty), (tx, ty + 1), (tx - 1, ty),
                                    (tx - 1, ty + 1), (tx + 1, ty + 1)) if c in reach]
        if steps and min(steps) <= THREAT_STEPS:
            _threat["on"] = True
            return True
    return False


def sun_fixtures_here(obs: dict, puzzle: dict) -> bool:
    """Does this room's grid hold the Sun Lattice the puzzle state names?

    #1146: a Vault Hand that carries the hero out of a locked Sun Lattice
    room (stage-7 room 164) back to the foyer (room 163) leaves
    room_puzzle_kind / room_puzzle_locked and the sl_* fixture table as they
    were. The solver then struck vanes that are floor in the foyer: 45
    strikes over ten failed stances, 1,700 frames in place. A Helio Vane is
    a BGT_PILLAR cell and the crystal a BGT_CRYSTAL one (sun_lattice.h);
    with none of them on the grid there is no lattice here to solve.
    """
    tiles, room_w, room_h = _rp().observation_grid(obs)

    def tile(x, y):
        return tiles[y * room_w + x] if 0 <= x < room_w and 0 <= y < room_h else None
    if any(tile(x, y) == BGT_PILLAR for x, y, _ang, _solved in puzzle.get("vanes", [])):
        return True
    cx, cy = puzzle.get("sl_crystal", (0xFF, 0xFF))
    return tile(cx, cy) == BGT_CRYSTAL


def puzzle_action(obs: dict, elapsed: int) -> int | None:
    """One pilot beat for a locked Trial puzzle, or None (not this room's
    business: no puzzle, solved, a guard to fight first, or no plan; the
    pilot carries on with its fight or route)."""
    puzzle = obs.get("puzzle") or {}
    if puzzle.get("kind") not in PUZZLE_KINDS or not puzzle.get("locked"):
        return None
    note_rune_press(obs, elapsed)
    if obs.get("world_mode") or threatened(obs, puzzle):
        return None
    if puzzle["kind"] == PUZZLE_SUN and not sun_fixtures_here(obs, puzzle):
        return None
    _enter_room(obs)
    if puzzle["kind"] == PUZZLE_PRISM:
        return prism_beat(obs, puzzle, elapsed)
    if puzzle["kind"] == PUZZLE_RUNE:
        return rune_beat(obs, puzzle, elapsed)
    return sun_beat(obs, puzzle, elapsed)
