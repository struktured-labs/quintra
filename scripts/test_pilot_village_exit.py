#!/usr/bin/env python3
"""The pilot leaves a village by the shortest street path, and qa_sweep keys
village streets apart (#1597).

A village is a 3x3 grid of streets on one room counter (63 or 136), left only
by the arrival square's north gate (town_layout.c). route_to_exit chose a
street door by the clock, so in lane 4's soak on main e363c7cc0 Wolfkin
walked village 2's road end to end five times and left after ~4,900 frames,
and qa_sweep's no_progress, keyed on the room counter, flagged the walk.

Synthetic, no ROM:
  * town_links reads the cart's table: 9 streets in each village, every link
    two-way, the gate only on the arrival square's north side;
  * from every street of both villages, following town_exit_dir reaches the
    gate in exactly the shortest number of doors;
  * on a street with all four doors open, route_to_exit heads for that door,
    whatever the clock and whichever way the hero came in;
  * qa_sweep.room_key differs per street and is unchanged outside a village.

Live, on the ROM: the soak's slow task (Wolfkin, the riftwild state after
stage 6, run seed 0xB0A75EED) leaves village 2 within VILLAGE_FRAMES of
entering it, through the gate, and no_progress stays quiet. Then the same
run deep in the village: on arrival the street byte is set to the oasis pool
(8), so the arrival's north door leads to the potters' yard (5), three
doors from the gate; the pilot walks 5 -> 4 -> 0 -> gate within DEEP_FRAMES.
"""
from __future__ import annotations

import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qa_sweep  # noqa: E402
import run_pyboy_checkpoints as rpc  # noqa: E402
from quintra_pyboy_env import (ACTION_DOWN, ACTION_LEFT, ACTION_RIGHT,  # noqa: E402
                               ACTION_UP)

ROOT = Path(__file__).resolve().parent.parent
W, H = rpc.ROOM_W, rpc.ROOM_H
FLOOR, DOOR = 1, 3
VILLAGE_FRAMES = 900
DEEP_FRAMES = 1500
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def street_with_four_doors() -> list[int]:
    tiles = [FLOOR] * (W * H)
    for x in range(W):
        tiles[x] = tiles[(H - 1) * W + x] = 2
    for y in range(H):
        tiles[y * W] = tiles[y * W + W - 1] = 2
    for x in (9, 10):
        tiles[x] = tiles[(H - 1) * W + x] = DOOR
    for y in (8, 9):
        tiles[y * W] = tiles[y * W + W - 1] = DOOR
    return tiles


def synthetic() -> None:
    for v, room in ((0, 63), (1, 136)):
        links = rpc.town_links()[v]
        check(len(links) == 9, f"village {room}: 9 streets")
        two_way = all(t == rpc.TOWN_NO_LINK or t == rpc.TOWN_GATE
                      or links[t][(d + 2) & 3] == s
                      for s, row in enumerate(links) for d, t in enumerate(row))
        check(two_way, f"village {room}: every street link is two-way")
        gates = [(s, d) for s, row in enumerate(links) for d, t in enumerate(row)
                 if t == rpc.TOWN_GATE]
        check(gates == [(0, 0)], f"village {room}: the only gate is the arrival's north side")
        # Shortest door count to the gate, by BFS over the links.
        dist = {0: 1}
        frontier = [0]
        while frontier:
            frontier = [t for s in frontier for t in links[s] if t < 9 and t not in dist
                        and not dist.update({t: dist[s] + 1})]
        for start in range(9):
            screen, doors = start, 0
            while screen != rpc.TOWN_GATE and doors < 12:
                way = rpc.town_exit_dir(room, screen)
                screen = links[screen][way] if way is not None else rpc.TOWN_NO_LINK
                doors += 1
                if screen == rpc.TOWN_NO_LINK:
                    break
            check(screen == rpc.TOWN_GATE and doors == dist[start],
                  f"village {room} street {start}: the gate in {doors} doors (shortest {dist[start]})")

    rpc._move["walkable"] = rpc.WALKABLE
    pad = {0: ACTION_UP, 1: ACTION_RIGHT, 2: ACTION_DOWN, 3: ACTION_LEFT}
    tiles = street_with_four_doors()
    for room, screen in ((136, 0), (136, 3), (136, 8), (63, 6), (63, 5)):
        way = rpc.town_exit_dir(room, screen)
        for entered in (0, 1, 2, 3, 0xFF):
            for elapsed in (0, 900, 1800):
                rpc.reset_pilot()
                obs = {"room": room, "town_screen": screen, "world_mode": False,
                       "world_screen": 34, "entered_from": entered,
                       "x": 72, "y": 60, "tiles": tiles, "hostiles": [], "pickups": []}
                got = rpc.route_to_exit(obs, elapsed)
                if got != pad[way]:
                    check(False, f"village {room} street {screen} (came {entered}, "
                                 f"clock {elapsed}): pad {got}, want door {way}")
                    break
        else:
            check(True, f"village {room} street {screen}: route_to_exit takes door {way}")

    base = {"room": 136, "world_screen": 34, "world_mode": False}
    keys = {qa_sweep.room_key(dict(base, town_screen=s)) for s in range(9)}
    check(len(keys) == 9, "qa_sweep.room_key tells the 9 streets apart")
    check(qa_sweep.room_key(dict(base, room=140, town_screen=None)) == (140, 34, False),
          "qa_sweep.room_key is unchanged outside a village")


def village_run(deep: bool) -> tuple[list[dict], list[int]]:
    """Run the soak's slow village task; with deep, start it at street 8."""
    import quintra_pyboy_env as qe
    orig = qe.QuintraPyBoyEnv.observe
    streets: list[int] = []
    poked = [False]

    def observe(self, *a, **k):
        obs = orig(self, *a, **k)
        town = obs.get("town_screen")
        if deep and town == 0 and not poked[0] and obs["room"] == 136:
            self.pb.memory[self.addrs["_run_state"] + 19] = 8   # world_return_screen
            poked[0] = True
            obs = orig(self, *a, **k)
            town = obs.get("town_screen")
        if town is not None and (not streets or streets[-1] != town):
            streets.append(town)
        return obs

    qe.QuintraPyBoyEnv.observe = observe
    try:
        args = types.SimpleNamespace(
        rom=ROOT / "rom/working/quintra.gbc", state_dir=ROOT / "tmp/stage-states",
        heroes=["wolfkin"], difficulty=["normal"], stages="6", kinds=["riftwild"],
        frames=4000, boss_frames=4000, seeds=[0xB0A75EED], shot_every=100000,
        out=ROOT / "tmp/test_pilot_village_exit")
        tasks = qa_sweep.state_tasks(args)
        check(len(tasks) == 1, f"one task for the soak's slow village run ({len(tasks)})")
        events = qa_sweep.run_task(tasks[0])["events"] if tasks else []
    finally:
        qe.QuintraPyBoyEnv.observe = orig
    return events, streets


def village_frames(events: list[dict]) -> int | None:
    rooms = [(e["frame"], e["detail"]) for e in events if e["kind"] == "room"]
    enter = next((f for f, d in rooms if d.split("->")[1].startswith("(136,")), None)
    leave = next((f for f, d in rooms if enter is not None and f > enter
                  and not d.split("->")[1].startswith("(136,")), None)
    return None if enter is None or leave is None else leave - enter


def live() -> None:
    events, _ = village_run(deep=False)
    took = village_frames(events)
    check(took is not None and took <= VILLAGE_FRAMES,
          f"Wolfkin leaves village 2 in {took} frames (<= {VILLAGE_FRAMES}; ~4,900 before #1597)")
    check(not any(e["kind"] == "no_progress" for e in events), "no no_progress event")
    events, streets = village_run(deep=True)
    took = village_frames(events)
    # The poke lands before street 0 is logged, so the walk starts at 8.
    check(streets == [8, 5, 4, 0],
          f"from the potters' yard the pilot walks the road home: streets {streets}")
    check(took is not None and took <= DEEP_FRAMES,
          f"and leaves through the gate in {took} frames (<= {DEEP_FRAMES})")


def main() -> int:
    synthetic()
    live()
    print(f"{'FAIL' if failures else 'PASS'} test_pilot_village_exit "
          f"({len(failures)} failure{'s' if len(failures) != 1 else ''})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
