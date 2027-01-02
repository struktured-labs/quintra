#!/usr/bin/env python3
"""Live-ROM contract (#2073): the Compass shows how to reach the !, not only
where it is, and reveals nothing the hero does not know.

Carmelo got lost with the ! on screen: the map lit one short corridor, only
when the next room was already known. Now, from the hero's room to the !, the
Compass lights the director's own route (dungeon_director_direction_from,
stepped room by room) in the ! colour (BGPAL_CRYSTAL) while its rooms are
known; the next room on it wears that colour too; where the route first
enters an unseen room the door toward it is lit, and the highlight stops.

For stages 1 to 4, from the room farthest from the !, knowing only it and
then half the map around it, this asks of the live grid:

  shape    the lit corridors are exactly the on-screen steps of the route,
           between neighbouring rooms the maze really joins, every room on
           it seen except possibly the last (the frontier room, whose node
           stays blank unless it is the !, and whose door is lit only out of
           the hero's room or a room the hero has visited);
  route    that path is the director's: each step is the first step of a
           breadth-first search (N, E, S, W) from that room to the !, on the
           host's mirror of the maze; on a Law Lock stage (no host mirror)
           the lit corridors must form one chain from the hero instead;
  next     the next room wears the ! colour when it is a plain known room;
  follow   walking the lit first step, room by room (marking each room
           seen and visited, as entering it does), reaches the ! within the
           stage's rooms.

The half-explored case charts rooms without walking them, so the route
there stops at the charted edge without a door; each step walked then
draws the door out of the hero's room.
"""
import sys
from pathlib import Path

from pyboy import PyBoy
import quintra_map_view
from quintra_vram import vram
from quintra_topology import STAGE_START, dungeon_maze_neighbor, dungeon_size
from test_compass_map import (
    BGT_MAP_BIG_GOAL, BGT_MAP_BIG_ROOM, BGT_MAP_PATH_H, BGT_MAP_PATH_V, BGT_VOID,
    GX, GY, SCREEN_ROOM, addr, close_compass, enter_fresh_cell0, map_tile,
    open_compass,
)

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
BGPAL_CRYSTAL = 2
SEEN = (20, 29, 31, 33)          # run_state dungeon_seen bytes, 8 cells each
VISITED = (53, 54, 55, 56)       # run_state dungeon_visited bytes
STAGES = (0, 1, 2, 3)


def attr(pb, x, y):
    return vram(pb, 1, 0x9800 + y * 32 + x)


def set_bits(pb, rs, offsets, cells):
    for k, off in enumerate(offsets):
        pb.memory[rs + off] = sum(1 << (c - 8 * k) for c in cells if 8 * k <= c < 8 * k + 8)


def corridor_xy(pb, a, b):
    """The two tiles of the corridor between neighbouring rooms a and b, as
    map_frame.c's corridor() draws them, or None with a room's place off
    screen."""
    dx, dy = quintra_map_view.view_shift(pb)       # tiles
    for c in (a, b):
        if not (0 <= GX[c] + dx <= 16 and 0 <= GY[c] + dy <= 14):
            return None
    if GY[a] == GY[b]:
        x = min(GX[a], GX[b]) + dx + 2
        y = GY[a] + dy
        return BGT_MAP_PATH_H, ((x, y), (x, y + 1))
    x = GX[a] + dx
    y = min(GY[a], GY[b]) + dy + 2
    return BGT_MAP_PATH_V, ((x, y), (x + 1, y))


def lit(pb, a, b):
    got = corridor_xy(pb, a, b)
    if got is None:
        return None
    tile, tiles = got
    return all(map_tile(pb, x, y) == tile and attr(pb, x, y) & 7 == BGPAL_CRYSTAL
               for x, y in tiles)


def neighbours(cell, size, seed, stage):
    return [n for n in (dungeon_maze_neighbor(cell, size, d, seed, stage)
                        for d in range(4)) if n is not None]


def first_step(start, goal, size, seed, stage):
    """dungeon_director_direction_from's BFS: N, E, S, W, first found."""
    parent, queue = {start: start}, [start]
    for cell in queue:
        for d in range(4):
            n = dungeon_maze_neighbor(cell, size, d, seed, stage)
            if n is None or n in parent:
                continue
            parent[n] = cell
            if n == goal:
                while parent[n] != start:
                    n = parent[n]
                return n
            queue.append(n)
    return None


def read_route(pb, here, size, seen, seed, stage):
    """Follow the lit corridors from the hero's room: the path the grid drew."""
    path, fails = [here], []
    while True:
        cell = path[-1]
        nxt = [n for n in neighbours(cell, size, seed, stage)
               if n not in path and lit(pb, cell, n)]
        if not nxt:
            break
        if len(nxt) > 1:
            fails.append(f"room {cell}: {len(nxt)} lit corridors leave it {nxt}")
        path.append(nxt[0])
        if nxt[0] not in seen:
            break
    return path, fails


def director_route(here, goal, size, seen, visited, seed, stage):
    """The director's route from here through known rooms, and the door
    into the first unseen room when the room before it is one the hero
    stands in or has visited."""
    want, cell = [here], here
    while cell != goal and len(want) <= size:
        nxt = first_step(cell, goal, size, seed, stage)
        if nxt is None:
            break
        if nxt not in seen:
            if cell == here or cell in visited:
                want.append(nxt)
            break
        want.append(nxt)
        cell = nxt
    return want


def lit_edges(pb, size, seed, stage):
    return {frozenset((a, b)) for a in range(size)
            for b in neighbours(a, size, seed, stage) if a < b and lit(pb, a, b)}


def check(pb, rs, stage, seed, seen, visited, tag):
    """Judge the open Compass; returns (route, failures, goal). The route is
    the director's (host mirror) or, on a Law Lock stage, the lit one."""
    size = dungeon_size(stage)
    here = pb.memory[rs + 1] - STAGE_START[stage]
    goal = pb.memory[addr("_reach_queue") + 184 + 9]      # map_view_goal
    law = pb.memory[addr("_ll_altar_n")] > 0
    fails = []
    if goal >= size or here == goal:
        return [here], fails, goal
    if law:
        # The Law Lock reroutes around closed gates: no host mirror, so read
        # the lit path from the hero (one chain, every edge on it lit).
        route, f = read_route(pb, here, size, seen, seed, stage)
        fails += [f"{tag}: {m}" for m in f]
    else:
        route = director_route(here, goal, size, seen, visited, seed, stage)
        want = {frozenset(e) for e in zip(route, route[1:])
                if corridor_xy(pb, *e) is not None}
        got = lit_edges(pb, size, seed, stage)
        for e in sorted(want - got, key=sorted):
            fails.append(f"{tag}: route edge {sorted(e)} is not lit (route {route})")
        for e in sorted(got - want, key=sorted):
            fails.append(f"{tag}: edge {sorted(e)} is lit off the route {route}")
    for cell in route[1:-1]:
        if cell not in seen:
            fails.append(f"{tag}: the route runs on past unseen room {cell}: {route}")
    last = route[-1]
    if last not in seen and len(route) > 1 and route[-2] != here \
            and route[-2] not in visited:
        fails.append(f"{tag}: a door into unseen room {last} is lit out of room "
                     f"{route[-2]}, which the hero never entered")
    if last not in seen and last != goal:
        xy = quintra_map_view.node_xy(pb, last)
        if xy is not None and map_tile(pb, *xy) != BGT_VOID:
            fails.append(f"{tag}: the frontier room {last} was drawn")
    nxt = route[1] if len(route) > 1 else None
    if nxt is None:
        fails.append(f"{tag}: nothing lit from room {here} toward the ! {goal}")
    elif nxt in seen and nxt != goal:
        xy = quintra_map_view.node_xy(pb, nxt)
        if xy is not None and map_tile(pb, *xy) == BGT_MAP_BIG_ROOM \
                and attr(pb, *xy) & 7 != BGPAL_CRYSTAL:
            fails.append(f"{tag}: the next room {nxt} is not lit")
    return route, fails, goal


def goto(pb, rs, player, stage, cell, seen, visited):
    close_compass(pb, addr("_loop_current_screen"), player)
    pb.memory[rs + 1] = STAGE_START[stage] + cell
    set_bits(pb, rs, SEEN, seen)
    set_bits(pb, rs, VISITED, visited)
    open_compass(pb, addr("_loop_current_screen"), wait_lcd=True)


def main():
    screen = addr("_loop_current_screen")
    rs = addr("_run_state")
    player = addr("_player")
    pb = PyBoy(str(ROM), window="null", cgb=True)
    fails = []
    try:
        for _ in range(240):
            pb.tick()
        pb.button("start")
        for _ in range(30):
            pb.tick()
        pb.button("a")
        for _ in range(90):
            pb.tick()
        assert pb.memory[screen] == SCREEN_ROOM, "could not reach a live dungeon room"
        seed = sum(pb.memory[rs + 2 + i] << (i * 8) for i in range(4))
        enter_fresh_cell0(pb, rs, player, seed)
        open_compass(pb, screen, wait_lcd=True)
        for stage in STAGES:
            size = dungeon_size(stage)
            pb.memory[rs + 11] = stage                 # bosses beaten
            pb.memory[rs + 37] = 0
            # Start in the room farthest from the ! (the cartridge's goal
            # for this stage's progress), so the route is long.
            goto(pb, rs, player, stage, 0, {0}, {0})
            goal = pb.memory[addr("_reach_queue") + 184 + 9]
            dist, queue = {goal: 0}, [goal]
            for cell in queue:
                for n in neighbours(cell, size, seed, stage):
                    if n not in dist:
                        dist[n] = dist[cell] + 1
                        queue.append(n)
            far = max(dist, key=lambda c: (dist[c], -c))
            for start, known in (("alone", 1), ("half explored", size // 2)):
                # A connected explored region around the start, breadth first.
                seen, queue = [far], [far]
                for cell in queue:
                    for n in neighbours(cell, size, seed, stage):
                        if n not in seen and len(seen) < known:
                            seen.append(n)
                            queue.append(n)
                # Half the map is charted, not walked: only the start is
                # visited, so no door leads out of a room the hero never saw.
                seen, visited = set(seen), {far}
                here = far
                goto(pb, rs, player, stage, here, seen, visited)
                steps = 0
                while True:
                    tag = f"stage {stage + 1} {start}, room {here}"
                    path, f, goal = check(pb, rs, stage, seed, seen, visited, tag)
                    if not steps:
                        pb.screen.image.save(
                            ROOT / "tmp" / f"map-route-s{stage + 1}-{start.split()[0]}.png")
                    fails += f
                    if goal >= size or here == goal or len(path) < 2:
                        break
                    here = path[1]
                    seen.add(here)
                    visited.add(here)
                    steps += 1
                    if steps > size:
                        fails.append(f"{tag}: following the lit route never reached the ! {goal}")
                        break
                    goto(pb, rs, player, stage, here, seen, visited)
                law = " (Law Lock)" if pb.memory[addr("_ll_altar_n")] else ""
                print(f"[map-route] stage {stage + 1} {start:13} from room {far}: {steps} steps to the ! "
                      f"({'reached' if here == goal else 'NOT reached'}){law}", flush=True)
                if here != goal and goal < size:
                    fails.append(f"stage {stage + 1} {start}: stopped at room {here}, ! is {goal}")
    finally:
        pb.stop(save=False)
    for f in fails:
        print("  FAIL", f)
    print(f"[map-route] {'FAIL' if fails else 'PASS'} the Compass lights the way to the ! "
          "over known rooms, and stops at the frontier")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
