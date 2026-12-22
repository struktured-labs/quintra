#!/usr/bin/env python3
"""#1548: the pilot never chooses intact loose floor as a place to stand.

A shut trapdoor (BGT_HATCH, tile 43) opens on its own timer whoever stands on
it, so it now reads as warning floor with 42 and 44 (test_pilot_crumble_floor
covers that arm). Intact loose floor (BGT_CRUMBLE, 41) is different: it only
cracks once the feet touch it, so routes may still cross it. A pose the pilot
ends a route on, though, is where it then stands and fires: on 41 that starts
the crack, and #1527's escape has to walk it off mid-fight. So a firing pose
(_route_to_lane) or a pickup pose (route_to_pickup) on 41 is taken only when
no firm one will do (prefer_firm). No ROM:

  1. crumble_cells finds 41 only in a room with moving cells (hole_count),
     not in Hexa's arena (40..54 are its body art) or the Riftwild.
  2. prefer_firm drops loose goals, and keeps them all when nothing else is
     left.
  3. _route_to_lane and route_to_pickup hand _bfs no goal on loose floor
     while a firm one exists; with hole_count 0 the same room keeps them
     (the control: the filter is what removes them).
  4. _route_to_lane keeps the retreat radius first (#893/#912): when every
     firing pose outside it is loose floor, those poses stay the goals.
  5. Live guard, Picsean s8 court seed 1, the #1548 report's run. Bloodmoon
     room 165 (two loose-floor cells) is played as the pilot plays it, with
     no fall and no death. Then, SETTLE frames into the first room with a
     shut hatch, the hero's feet are put on it with a full shut spell left,
     and the pilot must be off it within LEAVE_BY frames, before it warns.
     This arm guards against a fall; it does not tell this pilot from
     #1527's, whose route here walks off the hatch anyway (both about 20
     frames) and never stops on loose floor (a cell cracks under the feet at
     once, and #1527 escapes it). Arms 1-4 are the ones red on #1527.
     Which rooms a seed visits moves with any change to the cart's frame
     timing, so the runs in LIVE_SEEDS are played until both the room and a
     hatch have been met; a fall or a moving-cell death fails in any of them.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow --with numpy \\
        python scripts/test_pilot_crumble_stance.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as rp  # noqa: E402

FLOOR, WALL, CRUMBLE = 1, 2, 41
LOOSE = {(6, 8), (7, 8), (6, 9), (7, 9)}       # one 2x2 cell of intact loose floor
FAILS: list[str] = []


def check(cond: bool, msg: str) -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {msg}")
    if not cond:
        FAILS.append(msg)


def room(hole_count: int = 1, world_mode: bool = False, x: int = 110,
         y: int = 52) -> dict:
    tiles = []
    for ty in range(rp.ROOM_H):
        for tx in range(rp.ROOM_W):
            edge = tx in (0, rp.ROOM_W - 1) or ty in (0, rp.ROOM_H - 1)
            tiles.append(WALL if edge else (CRUMBLE if (tx, ty) in LOOSE else FLOOR))
    return {"tiles": tiles, "x": x, "y": y, "hole_count": hole_count,
            "world_mode": world_mode, "stage_event_kind": 0, "hostiles": [],
            "projectiles": [], "pickups": []}


def captured_goals(call) -> set:
    """Run `call` with _bfs replaced, returning the goal set it was given."""
    seen = {}
    orig = rp._bfs

    def fake(tiles, room_w, room_h, start, goals, **kw):
        seen.setdefault("goals", set(goals))
        return None, {start: None}

    rp._bfs = fake
    try:
        call()
    finally:
        rp._bfs = orig
    return seen.get("goals", set())


def units() -> None:
    print("[cells] crumble_cells / prefer_firm")
    obs = room()
    tiles, w, _ = rp.observation_grid(obs)
    check(rp.crumble_cells(obs, tiles, w) == LOOSE, "a hole room's loose floor is found")
    check(not rp.crumble_cells(room(hole_count=0), tiles, w),
          "no moving cells (Hexa's art): nothing")
    check(not rp.crumble_cells(room(world_mode=True), tiles, w), "the Riftwild: nothing")
    firm = {(3, 3), (12, 8)}
    check(rp.prefer_firm(obs, tiles, w, firm | LOOSE) == firm,
          "loose goals drop while firm ones exist")
    check(rp.prefer_firm(obs, tiles, w, set(LOOSE)) == LOOSE,
          "only loose goals: all kept")
    check(rp.prefer_firm(room(hole_count=0), tiles, w, firm | LOOSE) == firm | LOOSE,
          "no moving cells: every goal kept")
    tiles_obs, _, _ = rp.observation_grid(obs)
    check(all(tiles_obs[cy * w + cx] == CRUMBLE for cx, cy in LOOSE),
          "observation_grid leaves intact loose floor crossable (41, not hazard)")


def route_goals() -> None:
    print("[routes] firing and pickup poses")
    # Every cell in columns 4..9 of rows 8..9 is a firing pose (the loose
    # cell sits in the middle); the hero stands well away at (110, 52).
    lane_cells = {(x, y) for x in range(4, 10) for y in (8, 9)}
    orig = rp.hostile_firing_action

    def firing(obs, enemy, max_range, player_x=None, player_y=None):
        if player_x is None:
            return 0
        return rp.ACTION_LEFT if ((player_x + 2) // 8, (player_y + 8) // 8) in lane_cells else 0

    rp.hostile_firing_action = firing
    enemy = {"x": 20, "y": 64, "kind": 0}
    try:
        for holes, want_loose in ((1, False), (0, True)):
            goals = captured_goals(lambda: rp._route_to_lane(room(holes), enemy))
            label = "hole room" if holes else "control, no moving cells"
            check(bool(goals) and bool(goals & LOOSE) == want_loose,
                  f"_route_to_lane ({label}): {len(goals)} goals, "
                  f"{len(goals & LOOSE)} on loose floor")
        # Retreat radius first (#893/#912): every pose outside it is loose,
        # the firm ones are inside. The outside poses must survive, loose or
        # not, and _route_outside must say so.
        # The enemy stands on firm poses (10..11, 8..9), inside 24 px; the
        # loose cell's poses are 32-40 px out.
        near = {(10, 8), (10, 9), (11, 8), (11, 9)}
        lane_cells.clear()
        lane_cells.update(LOOSE | near)
        rp._route_outside["found"] = False
        goals = captured_goals(lambda: rp._route_to_lane(
            room(), {"x": 11 * 8 - 2, "y": 8 * 8 - 8, "kind": 0}, min_reach=24))
        check(rp._route_outside["found"] and goals == LOOSE,
              f"retreat radius outranks firm floor: {len(goals)} goals, "
              f"{len(goals & LOOSE)} loose, outside found "
              f"{rp._route_outside['found']}")
    finally:
        rp.hostile_firing_action = orig
    # A coin over the loose cell's top-right: its pose cells include loose
    # and firm ones.
    pickup = {"x": 58, "y": 62, "kind": 1}
    for holes, want_loose in ((1, False), (0, True)):
        goals = captured_goals(lambda: rp.route_to_pickup(room(holes), pickup))
        label = "hole room" if holes else "control, no moving cells"
        check(bool(goals) and bool(goals & LOOSE) == want_loose,
              f"route_to_pickup ({label}): {len(goals)} goals, "
              f"{len(goals & LOOSE)} on loose floor")


HATCH = 43
HOLE_MAX = 4                  # trap_holes.h
HATCH_SHUT = 1 << 4           # HOLE_HATCH << 4 | HOLE_SHUT
LIVE = ("picsean", "court")
# Seed 1 is the #1548 report's; 4-7 meet a hatch in their first room.
LIVE_SEEDS = (1, 4, 5, 6, 7, 2, 3, 8)
REPORT_ROOM = 165             # Bloodmoon: the #1548 report's crumble field
REPORT_FRAMES = 600
SETTLE = 60
MAX_FRAMES = 7200
LEAVE_BY = 60                 # frames on the hatch, well inside HATCH_SHUT_PASSES (120)


def shut_hatch(mem, holes: int, tiles: list[int], width: int, hero_cell):
    """(slot, top-left tile) of a closed hatch the hero is not on, or None."""
    for i in range(mem[holes + 3 * HOLE_MAX]):
        if mem[holes + HOLE_MAX + i] != HATCH_SHUT:
            continue
        cell = mem[holes + i]
        cx, cy = (cell & 0x0F) * 2, (cell >> 4) * 2
        quarters = {(cx + dx, cy + dy) for dy in (0, 1) for dx in (0, 1)}
        if hero_cell not in quarters and all(
                tiles[y * width + x] == HATCH for x, y in quarters):
            return i, (cx, cy)
    return None


def live() -> None:
    """Runs until REPORT_ROOM was played and a hatch planted, or no seed is left."""
    best = 0
    hatch = False
    for seed in LIVE_SEEDS:
        fails = len(FAILS)
        frames, planted = live_run(seed, best < REPORT_FRAMES, not hatch)
        if len(FAILS) > fails:
            return
        best, hatch = max(best, frames), hatch or planted
        if best >= REPORT_FRAMES and hatch:
            break
    check(best >= REPORT_FRAMES, f"room {REPORT_ROOM} played {best} frames with "
          f"moving cells, no fall, no death (need {REPORT_FRAMES})")
    check(hatch, "a shut hatch was met and planted (add seeds to LIVE_SEEDS if not)")


def live_run(seed: int, want_report: bool, want_hatch: bool) -> tuple[int, bool]:
    """One qa_sweep-style run: room REPORT_ROOM is walked as the pilot plays
    it, and the first shut hatch met is planted under the feet. Ends once it
    has what is still wanted. Returns (frames in REPORT_ROOM, hatch left)."""
    from quintra_pyboy_env import QuintraPyBoyEnv
    from qa_sweep import DIALOG, ROOM, seed_run

    hero, kind = LIVE
    print(f"[live] {hero} s8 {kind} seed {seed}")
    env = QuintraPyBoyEnv(ROOT / "rom" / "working" / "quintra.gbc")
    env.load_state(ROOT / "tmp" / "stage-states" / f"quintra-stage-08-{kind}-{hero}.pyboy")
    pb, mem = env.pb, env.pb.memory
    seed_run(mem, env.addrs["_run_state"], seed)
    player, holes = env.addrs["_player"], env.addrs["_trap_holes"]
    rp.reset_pilot()
    report_frames = 0
    hole_room = since = planted = None
    for frame in range(MAX_FRAMES):
        action = 0
        screen = mem[env.addrs["_loop_current_screen"]]
        if screen == ROOM:
            obs = env.observe()
            tiles, width, _ = rp.raw_grid(obs)
            feet = ((obs["x"] + 8) // 8, (obs["y"] + 12) // 8)
            on = tiles[feet[1] * width + feet[0]] if obs.get("hole_count") else -1
            if on == rp.BGT_PIT:
                check(False, f"a fall in room {obs['room']} at frame {frame}")
                return report_frames, False
            if obs["hp"] == 0:
                # A death on a moving cell is this test's; one to a Shade
                # elsewhere only ends the run (the checks below judge it).
                check(on not in (CRUMBLE, rp.BGT_CRACKING, HATCH, rp.BGT_HATCH_WARN),
                      f"the hero died on a moving cell in room {obs['room']} at frame {frame}")
                print(f"  note: the run ended in a death in room {obs['room']} at frame {frame}")
                break
            if obs["room"] == REPORT_ROOM and obs.get("hole_count"):
                report_frames += 1
            if planted is None and obs.get("hole_count") and obs["hp"]:
                if hole_room != obs["room"]:
                    hole_room, since = obs["room"], frame
                elif frame - since >= SETTLE:
                    found = shut_hatch(mem, holes, tiles, width, feet)
                    if found:
                        slot, (cx, cy) = found
                        x, y = cx * 8 + 4 - 8, cy * 8 + 4 - 12
                        mem[player + 9], mem[player + 10] = x & 0xFF, x >> 8
                        mem[player + 11], mem[player + 12] = y & 0xFF, y >> 8
                        # A full shut spell left: the warning is 120 passes out.
                        mem[holes + 2 * HOLE_MAX + slot] = 120
                        planted = (frame, slot, {(cx + dx, cy + dy) for dy in (0, 1)
                                                 for dx in (0, 1)}, obs["room"])
                        obs = env.observe()
                        feet = ((obs["x"] + 8) // 8, (obs["y"] + 12) // 8)
            if planted and len(planted) == 4:
                took = frame - planted[0]
                if feet not in planted[2]:
                    check(took <= LEAVE_BY, f"off a planted shut hatch in room "
                          f"{planted[3]} {took} frames after the plant (limit {LEAVE_BY})")
                    planted = planted + ("done",)
                elif mem[holes + HOLE_MAX + planted[1]] != HATCH_SHUT or took > LEAVE_BY:
                    check(False, f"still on the planted hatch in room {planted[3]} "
                          f"{took} frames after the plant")
                    return report_frames, False
            if ((not want_hatch or (planted and len(planted) == 5))
                    and (not want_report or report_frames)
                    and obs["room"] != REPORT_ROOM):
                break
            action = rp.controller_action(obs, frame)
        elif screen == DIALOG and frame % 16 < 4:
            action = 0x10
        env._set_action(action)
        pb.tick()
    return report_frames, planted is not None and len(planted) == 5


def main() -> int:
    units()
    route_goals()
    if "--no-rom" not in sys.argv:
        live()
    if FAILS:
        print(f"[pilot-crumble-stance] FAIL {len(FAILS)}")
        return 1
    print("[pilot-crumble-stance] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
