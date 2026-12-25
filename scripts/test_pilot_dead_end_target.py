#!/usr/bin/env python3
"""The PyBoy pilot passes over a target it cannot reach or hurt (#1052).

In sealed wide courts the pilot parked by the east door: the nearest body was
one no pose reaches, the #1046 detour walked toward it and gave up, and the
next beat picked the same body again while survivors elsewhere kept the room
sealed. A detour that finds no route, or a second breaker trip on a target
whose HP has not fallen, now shuns that target for SHUN_FRAMES, and the pilot
takes the nearest other live hostile, on screen or off.

* Unit: pick_target skips a shunned body for an off-screen one, comes back
  to it when the shun expires, and keeps it when nothing else is left.
* Room-102 fixture (#1121): lane6's stage 4-5 sweep parked Easy Picsean at
  (214, 53) by room 102's east door (run seed 0x13371337) for the rest of
  a 10,800-frame task. The test now builds that room itself instead of
  walking the route there, which moved with every change to loop timing or
  enemy movement: boot Easy Picsean into stage 4, enter cell 15 from cell
  16 through the east door as the route did, and pilot from phase 0. A
  Hornet (kind 2) at about (154, 45) is the body no pose reaches; the
  pilot must shun it (fixture check) and still leave within FIXTURE_FRAMES
  (it leaves at ~2,470; 2,000-3,850 over phases 0-3 and 7). With _shun
  disabled it parks at (214, 53) for all 7,000 frames at phases 0, 1, 2
  and 7, on this ROM and on main 8eca1518.
  The old route repro (Easy Corvin from the stage-4 sanctuary state) still
  runs with QUINTRA_PILOT_ROUTE_REPRO=1. It is not a #1052 check: from its
  doorway Corvin leaves 102 on the same frame with the shun disabled.
* qa_sweep's enemy_in_wall now checks wide courts (#1059: a Rift Ooze
  fragment spawned inside a hedge sealed Easy Wolfkin's stage-4 room 94 for
  good). Synthetic: a frozen fragment is named, a perched Flutterbat, a body
  crossing the hedge, a body beside it and a body asleep off camera are not.

  uv run --with "pyboy==2.7.0" --with pillow --with numpy \
      python scripts/test_pilot_dead_end_target.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import qa_sweep  # noqa: E402
import run_pyboy_checkpoints as pilot  # noqa: E402

STATES = ROOT / "tmp/stage-states"
WILL_CHARGE_OFFSET = 42    # player_state_t.will_charge (player.h)
WILL_LEVEL_OFFSET = 48     # player_state_t.will_level, banked pips
FIXTURE_FRAMES = 6000    # the pilot leaves the fixture's room 102 at ~2,470
ROUTE_REPRO = os.environ.get("QUINTRA_PILOT_ROUTE_REPRO") == "1"
FRAMES = 12000           # the pilot leaves room 102 at ~7,200-9,400
PHASES = (0, 1, 2, 3)    # extra ticks after the state loads (#1121)
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def unit() -> None:
    near = {"slot": 16, "kind": 0, "x": 224, "y": 32, "hp": 2}       # walled in
    far = {"slot": 1, "kind": 12, "x": 192, "y": 160, "hp": 9}       # off screen
    obs = {"x": 223, "y": 56, "room": 94, "world_screen": 8,
           "hostiles": [near, far]}
    pilot.reset_pilot()
    check(pilot.pick_target(obs, 0) is near, "the nearest body is the target")
    pilot._shun(obs, near, 100)
    check(pilot.pick_target(obs, 101) is far,
          "a shunned body gives way to the off-screen one")
    check(pilot.pick_target(obs, 100 + pilot.SHUN_FRAMES + 1) is near,
          "and the shun expires")
    obs["hostiles"] = [near]
    check(pilot.pick_target(obs, 101) is near,
          "a shunned body is still the target when it is the only one")
    obs["room"] = 95
    obs["hostiles"] = [near, far]
    check(pilot.pick_target(obs, 101) is near, "a shun belongs to its room")
    pilot.reset_pilot()


def first_trip_shuns_an_unhurt_target() -> None:
    """#1141: the breaker shuns at its first trip a target that took no damage
    while the hero stayed in one spot for the window; a target that was hurt
    keeps the #975 detour and is shunned only on a second trip (#1052)."""
    floor = [1] * (20 * 17)

    def hold(hp_fall: bool) -> dict:
        body = {"slot": 6, "kind": 2, "x": 154, "y": 46, "hp": 4}
        other = {"slot": 0, "kind": 34, "x": 96, "y": 24, "hp": 120}
        obs = {"x": 206, "y": 53, "room": 102, "world_screen": 8,
               "tiles": floor, "hostiles": [body, other]}
        pilot.reset_pilot()
        for f in range(pilot.DITHER_FRAMES + 2):
            if hp_fall and f == 100:
                body["hp"] = 3
            obs["y"] = 53 + (f % 3)              # the UP/DOWN shuffle
            pilot.break_dither(obs, 0x01 if f % 2 else 0x04, 5000 + f)
        shunned = dict(pilot._shunned)
        pilot.reset_pilot()
        return shunned

    check((102, 8, 6) in hold(hp_fall=False),
          "an unhurt target is shunned at the first trip")
    check((102, 8, 6) not in hold(hp_fall=True),
          "CONTROL: a target hurt in the window keeps its detour, no shun")


def sweep(hero: str, seed: int, frames: int, kind: str = "boss",
          phase: int = 0) -> list[dict]:
    state = STATES / f"quintra-stage-04-{kind}-{hero}-easy.pyboy"
    out = ROOT / f"tmp/pilot-dead-end/{hero}"
    task = dict(rom=str(ROOT / "rom/working/quintra.gbc"), state=str(state),
                kind=kind, name=f"easy-{hero}-s4-{kind}-{seed:08x}",
                run_seed=seed, frames=frames, shot_every=frames, out=str(out),
                phase_ticks=phase)
    events = qa_sweep.run_task(task).get("events", [])
    errors = [e for e in events if e["kind"] == "task_error"]
    if errors:
        check(False, f"{hero}: task error {errors[0]['detail']}")
    return events


def corvin_leaves_room_102() -> None:
    tried = []
    for phase in PHASES:
        events = sweep("corvin", 0x13371337, FRAMES, "sanctuary", phase)
        rooms = [e["detail"] for e in events if e["kind"] == "room"]
        entered = any(d.split("->")[1].startswith("(102,") for d in rooms)
        left = any(d.split("->")[0].startswith("(102,") for d in rooms)
        tried.append((phase, entered, left, rooms[-3:]))
        if entered and left:
            break
    print(f"  phases (extra ticks, entered 102, left 102): "
          f"{[(p, e, l) for p, e, l, _ in tried]}")
    check(any(e for _, e, _, _ in tried),
          f"the route reaches room 102 (fixture check; rooms {tried[-1][3]})")
    check(any(e and l for _, e, l, _ in tried),
          "Corvin leaves room 102 instead of parking at its east door")


def picsean_leaves_room_102_fixture() -> None:
    # Which body the fight leaves over depends on the frame it starts on: on
    # one build in a few, one phase in eight has none to shun (#1820). Every
    # phase tried must leave the room; one must shun.
    for phase in PHASES:
        shunned, how = picsean_in_room_102(phase)
        if shunned:
            break
    check(shunned, how)


def picsean_in_room_102(phase: int) -> tuple[bool, str]:
    import test_stage_archetypes as tsa
    from make_stage_states import boot_to_stage
    from quintra_pyboy_env import QuintraPyBoyEnv
    from quintra_tmp import tmp_root

    tsa.select_rom_topology(tsa.ROM)
    addrs = tsa.symbol_addresses(tsa.ROM)
    pb, _ram, _entry = boot_to_stage(tsa.ROM, addrs, 4, "easy", 3)  # Picsean
    # Cell 16 is room 103; direction 3 crosses its west door into 102.
    tsa.enter_cell(pb, addrs, 4, 0x13371337, 15, source=(16, 3))
    for _ in range(phase):
        pb.tick()
    with tempfile.TemporaryDirectory(dir=tmp_root()) as scratch:
        state = Path(scratch) / "room102.state"
        with open(state, "wb") as f:
            pb.save_state(f)
        pb.stop(save=False)
        env = QuintraPyBoyEnv(tsa.ROM)
        env.load_state(state, require_manifest=False)
    # Enter with an empty Will meter. The fixture needs the room's bodies
    # alive when the pilot reaches them, and a MAX banked on the way in clears
    # them first. Since #1131 Picsean's stage-4 boot runs at mastery L3, whose
    # faster clock reached room 102 with Will 71 (39 before), and the MAX
    # killed all four bodies at once, so no shun happened.
    env.pb.memory[tsa.PL + WILL_CHARGE_OFFSET] = 0
    env.pb.memory[tsa.PL + WILL_LEVEL_OFFSET] = 0
    shuns: list[tuple] = []
    real_shun = pilot._shun

    def shun(obs, enemy, elapsed):
        shuns.append((elapsed, obs.get("room"), enemy.get("kind"),
                      enemy["x"], enemy["y"]))
        real_shun(obs, enemy, elapsed)

    pilot.reset_pilot()
    pilot._shun = shun
    left = None
    try:
        obs = env.observe()
        check(obs["room"] == 102 and (obs["x"], obs["y"]) == (224, 60),
              f"the fixture starts at room 102's east door "
              f"(room {obs['room']}, pose {(obs['x'], obs['y'])})")
        for frame in range(FIXTURE_FRAMES):
            obs = env.observe()
            if obs["room"] != 102:
                left = frame
                break
            env._set_action(pilot.controller_action(obs, frame))
            env.pb.tick()
        last = (obs["x"], obs["y"])
    finally:
        pilot._shun = real_shun
        pilot.reset_pilot()
        env.pb.stop(save=False)
    print(f"  shuns {shuns[:3]}, left room 102 at {left}")
    check(left is not None,
          "Picsean leaves room 102 instead of parking at its east door"
          + ("" if left is not None
             else f" (still at {last} after {FIXTURE_FRAMES} frames)"))
    return any(room == 102 for _, room, *_ in shuns), (
        "the pilot shuns a body in room 102 (fixture check: the room "
        "still holds a target no pose reaches)")


def walled_fragment_is_named() -> None:
    # A 31x31 court: open floor with one hedge tile (21) at (28, 4), where
    # #1059's Rift Ooze fragment froze (6x6 at (224, 32)).
    w = h = 31
    world = [1] * (w * h)
    world[4 * w + 28] = 21
    obs = {"world_width": 248, "world_height": 248, "world_mode": False,
           "tiles": [1] * (20 * 17), "world_tiles": world}
    frag = {"slot": 16, "kind": 0, "x": 224, "y": 32, "hitbox": 0x66}
    limit = qa_sweep.ENEMY_WALL_FRAMES

    def run(body, frames, move=False):
        counts, poses, hits = {}, {}, []
        for f in range(frames):
            if move:
                body = {**body, "x": body["x"] + (f % 2)}   # wobbles a pixel
            t = qa_sweep.enemy_wall_step(counts, poses, obs, body)
            if t is not None:
                hits.append((f, t))
        return hits

    check(run(frag, limit + 10) == [(limit, 21)],
          "a fragment frozen in a wide court's hedge is named (tile 21)")
    check(run({**frag, "kind": 12}, limit + 10) == [],
          "a Flutterbat perched over the hedge is not")
    check(run(frag, limit + 10, move=True) == [],
          "a body moving across the hedge is not")
    # #1097: a kind-0 fragment walks by the hero's rule; at x 216 its body
    # row overlaps the pillar, a pose the game refuses. A tile clear is fine.
    check(run({**frag, "x": 208}, limit + 10) == [],
          "a body a tile clear of the hedge is not")
    check(run({**frag, "kind": 6, "on_screen": False}, limit + 10) == [],
          "a body asleep off camera over the hedge is not (#1063)")


def main() -> int:
    print("[pilot-dead-end] pick_target passes over a shunned body")
    unit()
    first_trip_shuns_an_unhurt_target()
    print("[pilot-dead-end] room-102 fixture: Easy Picsean, seed 13371337, "
          "east door")
    picsean_leaves_room_102_fixture()
    if ROUTE_REPRO:
        print("[pilot-dead-end] route repro: Easy Corvin, stage 4 sanctuary")
        corvin_leaves_room_102()
    print("[pilot-dead-end] enemy_in_wall in a wide court (#1059)")
    walled_fragment_is_named()
    if failures:
        print(f"[pilot-dead-end] FAIL {len(failures)}")
        return 1
    print("[pilot-dead-end] PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
