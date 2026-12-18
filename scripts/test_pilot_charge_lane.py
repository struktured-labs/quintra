#!/usr/bin/env python3
"""The PyBoy pilot steps out of a Charger's lane (#1495).

Orc, Rope, Bog Toad and Frost Lancer run enemy_ai.c charger_tick: lined up
within 8 px of the hero's row or column, one holds still and blinks white
with SFX_TICK for its telegraph (14-34 ticks), then charges 2-3 px a tick
down that fixed lane for up to 60 ticks. ai_data[2] is the mode (obs
"pattern": 1 telegraph, 2 charge) and ai_data[4] the dir8 heading (obs
"collapse"). In the stage 2/6/7 Normal soak every Orc hit came mid-charge
after a 30+-frame wind-up with the hero still in the lane, because
evade_filter steered round shots, hazard cells and giants only. hazard_score
now counts the lane ahead of a body in the last CHARGE_WARN_TICKS of its
wind-up or in its charge, as far as it runs within CHARGE_LOOKAHEAD ticks
(ai_data[3], obs "ai_timer", counts both down). Dodging the whole wind-up
and the whole run kept heroes in Orc rooms from closing in at all.

Checks, on synthetic observations (no ROM):
  - charge_lane covers every pose the cart would touch along the heading,
    and nothing behind the body or beside the lane's margin;
  - a wandering or recovering Charger, an early wind-up, and a non-Charger
    in mode 1, make no lane; the lane's length follows the timer;
  - evade_filter steps a hero standing in a winding-up Orc's lane out of it,
    and no pose of the chosen pad is in the lane within the horizon;
  - a walk beside the lane, and a room with only a wandering Orc, are kept;
  - CONTROL: the same body with its mode cleared (the old reading: no tell)
    leaves the hero in the lane, so the steering check is not vacuous.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import ACTION_LEFT, ACTION_UP  # noqa: E402

ORC = 4
TILES = [1] * (20 * 17)
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def orc(x, y, mode, heading, kind=ORC, hitbox=0x88, timer=4):
    return {"slot": 4, "kind": kind, "x": x, "y": y, "state": 0, "pattern": mode,
            "collapse": heading, "ai_timer": timer, "phase_timer": 0, "hp": 32,
            "vx": 0, "vy": 0, "hitbox": hitbox}


def obs(x, y, hostiles, class_id=0):
    return {"x": x, "y": y, "class_id": class_id, "hostiles": hostiles,
            "tiles": TILES, "room": 141, "world_screen": 0, "world_mode": 0,
            "projectiles": [], "pickups": [], "hazards": [], "active_charge": 0,
            "shield_timer": 0, "mp": 0, "hp": 10, "hp_max": 10}


def cart_touch(px, py, ox, oy, hb=0x88) -> bool:
    """entity.c aabb_overlap_player: hurtbox x+5..x+10, y+9..y+14."""
    return (px + 5 < ox + (hb >> 4) and px + 11 > ox
            and py + 9 < oy + (hb & 15) and py + 15 > oy)


def lane() -> None:
    o = orc(80, 40, 1, 4, timer=4)             # 4 ticks of wind-up left, south
    view = obs(0, 0, [o])
    # Every pose the body touches as it slides south within the look-ahead.
    reach = (pilot.CHARGE_LOOKAHEAD - 4) * 2
    hit = {(px, py) for step in range(0, reach + 1, 2)
           for px in range(50, 110) for py in range(10, 140)
           if cart_touch(px, py, 80, 40 + step)}
    check(all(pilot.hazard_score(view, px, py) for px, py in hit),
          f"every pose on the charge's path is a hazard ({len(hit)} poses)")
    behind = [(px, py) for px in range(60, 100) for py in range(-30, 20)
              if not any(cart_touch(px + d, py + e, 80, 40)
                         for d in range(-7, 8) for e in range(-7, 8))]
    check(not any(pilot.hazard_score(view, px, py) for px, py in behind),
          "nothing behind the body is in its lane")
    beside = [(px, 80) for px in (40, 41, 42, 118, 119, 120)]
    beside += [(84, 40 + reach + 14), (84, 40 + reach + 30)]
    check(not any(pilot.hazard_score(view, px, py) for px, py in beside),
          "poses clear of the lane's margin are not hazards")
    for mode in (0, 3):
        check(pilot.charge_lane(orc(80, 40, mode, 4)) is None,
              f"a Charger in mode {mode} (wander/recover) has no lane")
    check(pilot.charge_lane(orc(80, 40, 1, 4, timer=pilot.CHARGE_WARN_TICKS + 1)) is None,
          "an early wind-up has no lane yet (the hero may still close in)")
    short = pilot.charge_lane(orc(80, 40, 2, 4, timer=3))
    check(short is not None and short[3] == 40 + 8 + 6 + 3 * 2,
          f"a charge with 3 ticks left reaches 6 px ({short})")
    check(pilot.charge_lane(orc(80, 40, 1, 4, kind=5)) is None,
          "a non-Charger with ai_data[2] = 1 has no lane")
    west = pilot.charge_lane(orc(100, 60, 2, 6, timer=20))
    check(west is not None and west[0] < 100 - 6 - 30 and west[1] < 120 and west[2] > 40,
          f"a charge west reaches west only ({west})")


def steer() -> None:
    pilot._pace["rate"] = 1.0
    # Hero centre (88, 68), 20 px down a southward lane with 4 wind-up ticks
    # left, walking up into it (a melee hero closing on its target).
    o = orc(80, 40, 1, 4)
    view = obs(80, 56, [o])
    out = pilot.evade_filter(view, ACTION_UP)
    poses = pilot._path(view, out & 0x0F)
    check(out & 0x0F not in (ACTION_UP, 0),
          f"a hero walking up a wind-up's lane steps aside (pad {out & 0x0F:#x})")
    check(not pilot.hazard_score(view, *poses[-1]),
          "the chosen pad ends the horizon out of the lane")
    side = obs(30, 56, [o])
    check(pilot.evade_filter(side, ACTION_LEFT) == ACTION_LEFT,
          "a walk beside the lane is kept")
    calm = obs(80, 56, [orc(80, 40, 0, 4)])
    check(pilot.evade_filter(calm, ACTION_UP) == ACTION_UP,
          "a wandering Orc changes nothing")
    control = obs(80, 56, [orc(80, 40, 0, 4)])
    poses = pilot._path(control, pilot.evade_filter(control, ACTION_UP) & 0x0F)
    lane_box = pilot.charge_lane(o)
    in_lane = [p for p in poses
               if lane_box[0] < p[0] + 8 < lane_box[1] and lane_box[2] < p[1] + 12 < lane_box[3]]
    check(bool(in_lane), "CONTROL: without the tell the hero walks on up the lane")


def main() -> int:
    print("[pilot-charge-lane] units")
    lane()
    steer()
    print(f"[pilot-charge-lane] {'FAIL ' + str(len(failures)) if failures else 'PASS'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
