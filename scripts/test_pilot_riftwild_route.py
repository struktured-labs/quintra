#!/usr/bin/env python3
"""The PyBoy pilot's Riftwild router mirrors the cart and reaches every arch (#883).

run_pyboy_checkpoints.route_world copies a few cartridge facts by hand: the
regional Warden and arch screens (regional_riftwild.c), the Warden bits
(run_state.h), the arch tile and its cell (procgen.c), and room.c's rule that
a world screen is left over a BGT_PATH boundary tile on a side whose `edges`
bit is set. Before it existed the pilot looked only for gold door tiles and
loitered on the first field of all 50 Riftwild QA states. This pins those
copies to the source, walks the generated graph from each region's return
arch to its Warden and arch, and routes a synthetic 31x31 field.

Needs `make gen` (src/generated/zelda_overworld.c); no ROM.

  uv run --with pyboy python scripts/test_pilot_riftwild_route.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import ACTION_DOWN, ACTION_RIGHT, ACTION_UP  # noqa: E402

failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"{'PASS' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def c_array(src: str, name: str) -> tuple[int, ...]:
    m = re.search(rf"{name}\[3\]\s*=\s*\{{([^}}]*)\}}", src)
    return tuple(int(v) for v in re.findall(r"\d+", m.group(1))) if m else ()


def define(name: str) -> int | None:
    for h in (ROOT / "src").rglob("*.h"):
        m = re.search(rf"^#define\s+{name}\s+(0x[0-9A-Fa-f]+|\d+)", h.read_text(errors="replace"), re.M)
        if m:
            return int(m.group(1), 0)
    return None


def mirrors() -> None:
    rift = (ROOT / "src/game/regional_riftwild.c").read_text()
    check(c_array(rift, "regional_gate_screen") == pilot.WORLD_GATES,
          f"WORLD_GATES {pilot.WORLD_GATES} == regional_gate_screen")
    check(c_array(rift, "regional_guard_screen") == pilot.WORLD_GUARDS,
          f"WORLD_GUARDS {pilot.WORLD_GUARDS} == regional_guard_screen")
    bits = tuple(define(f"RIFT_REGION_GUARD_{i}_BIT") for i in (1, 2, 3))
    check(bits == pilot.WORLD_GUARD_BITS, f"WORLD_GUARD_BITS == RIFT_REGION_GUARD_n_BIT {bits}")
    check(define("BGT_PATH") == pilot.BGT_PATH, "BGT_PATH == tiles.h")
    check(define("BGT_PORTAL") == pilot.BGT_PORTAL, "BGT_PORTAL == tiles.h")
    gx, gy = pilot.WORLD_GATE_CELL
    procgen = (ROOT / "src/game/procgen.c").read_text()
    check(f"room_tilemap[{gy}][{gx}] = BGT_PORTAL;" in procgen,
          f"the arch is room_tilemap[{gy}][{gx}] in procgen.c")
    room = re.sub(r"\s+", " ", (ROOT / "src/game/room.c").read_text())
    check("== BGT_PATH && (zelda_overworlds[0] .screen_grid[run_state.world_screen].edges & (u8)(1u << dir))"
          in room, "room.c leaves a world screen over BGT_PATH on an `edges` side")
    # #899: knockback refuses a push onto any tile room.c would leave by.
    # room_exit_tile_at repeats room.c's door test, so both must keep the
    # same three exits (door, Riftwild path on an edge, walk-through secret).
    coll = re.sub(r"\s+", " ", (ROOT / "src/game/room_collision.c").read_text())
    check("t == BGT_DOOR" in coll and "== BGT_DOOR" in room,
          "room_exit_tile_at and room.c both leave by BGT_DOOR")
    check("t == BGT_PATH && (zelda_overworlds[0].screen_grid[run_state.world_screen].edges & (u8)(1u << dir))"
          in coll, "room_exit_tile_at leaves by BGT_PATH on an `edges` side, like room.c")
    check("HIDDEN_SECRET_WALK" in coll and "|| hidden_walk_at(tx, ty)))" in room,
          "room_exit_tile_at and room.c both leave by a walk-through secret")


def graph() -> None:
    edges = pilot.world_edges()
    check(len(edges) == 36, "36 generated Riftwild cells")
    returns = (0, 8, 21)        # regional_return_screen: each region's arrival
    for step in range(3):
        for goal in (pilot.WORLD_GUARDS[step], pilot.WORLD_GATES[step]):
            screen, path = returns[step], [returns[step]]
            for _ in range(36):
                if screen == goal:
                    break
                d = pilot.world_next_dir(screen, goal)
                if d is None:
                    break
                check_edge = (edges[screen] >> d) & 1
                if not check_edge:
                    break
                screen += (-6, 1, 6, -1)[d]
                path.append(screen)
            check(screen == goal, f"region {step + 1}: {returns[step]} -> {goal} via {path}")


def field(open_e: bool = True, open_s: bool = True) -> list[int]:
    w = h = 31
    tiles = [35] * (w * h)                       # BGT_GRASS
    for i in range(w):
        tiles[i] = tiles[(h - 1) * w + i] = 39  # tree line
        tiles[i * w] = tiles[i * w + w - 1] = 39
    if open_e:
        for y in range(6, 12):
            tiles[y * w + w - 1] = pilot.BGT_PATH
    if open_s:
        for x in range(7, 13):
            tiles[(h - 1) * w + x] = pilot.BGT_PATH
    return tiles


def obs(tiles: list[int], screen: int, x: int, y: int, flags: int, bosses: int = 1) -> dict:
    return dict(world_mode=True, world_screen=screen, world_tiles=tiles, world_width=248,
                world_height=248, tiles=tiles[:20 * 17], x=x, y=y, riftwild_flags=flags,
                bosses=bosses, room=19, entered_from=0xFF, hostiles=[], projectiles=[])


def route(o: dict) -> int | None:
    """route_world after the arrival settle window (stale first frames)."""
    act = None
    for _ in range(pilot.WORLD_SETTLE_CALLS + 1):
        act = pilot.route_world(o)
    return act


def routing() -> None:
    pilot.reset_pilot()
    stale = obs(field(open_e=False, open_s=False), 0, 72, 60, 0x04)
    acts = [pilot.route_world(stale) for _ in range(pilot.WORLD_SETTLE_CALLS)]
    check(acts == [0] * pilot.WORLD_SETTLE_CALLS and not pilot._blocked_world_edges,
          "a fresh screen holds still and strikes nothing while its tiles settle")
    # #979: leaving a Colossus arena, world_screen already named field 8
    # while the grid was still the 28x17 arena, for longer than the settle
    # window. Routing on it struck all of screen 8's exits for the state.
    pilot.reset_pilot()
    arena = [1] * (28 * 17)
    stale_arena = dict(obs(arena, 8, 208, 64, 0x04), world_width=224, world_height=136)
    acts = [pilot.route_world(stale_arena) for _ in range(4 * pilot.WORLD_SETTLE_CALLS)]
    check(acts == [0] * len(acts) and not pilot._blocked_world_edges,
          "a field screen still showing the arena's grid holds and strikes nothing (#979)")
    first8 = pilot.world_next_dir(8, 17)
    act = route(obs(field(), 8, 72, 60, 0x04))
    check(act != 0 and first8 is not None and not pilot._blocked_world_edges,
          f"once the field streams in it settles afresh and routes (got {act:#x})")
    check(pilot.RIFT_DEN_SCREEN_BASE == int(re.search(
        r"#define RIFT_DEN_SCREEN_BASE\s+(\d+)",
        (ROOT / "src/game/run_state.h").read_text()).group(1)),
        "RIFT_DEN_SCREEN_BASE mirrors run_state.h")
    pilot.reset_pilot()
    # Screen 0 (edges E+S), region 1, Warden cleared: the arch is screen 8.
    first = pilot.world_next_dir(0, 8)
    check(first in (1, 2), f"screen 0 -> arch 8 leaves east or south (got {first})")
    act = route(obs(field(), 0, 72, 60, 0x04))
    want = ACTION_RIGHT if first == 1 else ACTION_DOWN
    check(act == want, f"field route heads for that exit (got {act:#x}, want {want:#x})")
    # The same side cut off: struck for this state, and the other exit is used.
    pilot.reset_pilot()
    cut = field(open_e=first != 1, open_s=first != 2)
    act = route(obs(cut, 0, 72, 60, 0x04))
    check((0, first) in pilot._blocked_world_edges and act in (ACTION_RIGHT, ACTION_DOWN, ACTION_UP)
          and act != want, f"an unreachable exit is struck and another taken (got {act:#x})")
    # On the woken arch's screen the goal is the portal cell.
    pilot.reset_pilot()
    gx, gy = pilot.WORLD_GATE_CELL
    act = route(obs(field(), 8, gx * 8 - 2, gy * 8 - 8, 0x04))
    check(act == 0, "standing on the arch holds still (the cart takes the portal)")
    # Water east of the arch (gate 21 after stage 8): the aligned cell (10, 8)
    # is never open, so approach from (9, 8) and step onto the portal.
    pilot.reset_pilot()
    pond = field()
    for y in range(6, 11):
        for x in (11, 12):
            pond[y * 31 + x] = 97
    act = route(obs(pond, 8, 62, 56, 0x04))
    check(act == ACTION_RIGHT, f"a pond beside the arch: approach from the west (got {act:#x})")
    check(route(obs(pond, 8, 73, 56, 0x04)) == 0, "on the portal with water east of it: hold")
    # Warden not cleared yet: region 1's goal is the guard screen, not the arch.
    check(pilot.world_goal_screen(obs(field(), 0, 0, 0, 0x00)) == (3, False),
          "an uncleared Warden comes before the arch")
    check(pilot.world_goal_screen(obs(field(), 0, 0, 0, 0x08, bosses=5)) == (21, True),
          "region step from bosses_beaten (5 -> step 1, gate 21)")


def main() -> int:
    mirrors()
    graph()
    routing()
    print(f"{'FAIL' if failures else 'PASS'} pilot Riftwild route ({len(failures)} failures)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
