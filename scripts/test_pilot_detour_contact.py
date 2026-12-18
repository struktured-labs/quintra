#!/usr/bin/env python3
"""#1495: a dither detour never holds a firing pose with its target on the hero.

The soak's largest non-Colossus death cluster was the Dread Reaper hunt: 15
of 170 deaths, and on main b30c7bfb5 Picsean died in stage-3 room 56 on 3 of
3 seeds. Traced: the retreat branch fires one beat in four along the lane
and backs off on the other three; break_dither read that UP/DOWN alternation
as a stall and started a 240-frame detour on the Reaper, and the detour held
its lane at any range ("lane: fire, else route"). The hero stood still firing
point-blank while the 160-HP, 2-damage Reaper walked onto it each time its
invulnerability ran out.

  1. detour_too_close follows the hitbox nibbles against the hero's
     x+5..x+11, y+9..y+15 hurtbox, with DETOUR_CONTACT_MARGIN px of slack.
  2. A detour beat on a target that close passes the routed beat (the
     retreat) through unchanged; the detour stays armed.
  3. A detour beat on the same target in a lane at range still fires.

No ROM: synthetic observations.

  uv run --with pyboy python scripts/test_pilot_detour_contact.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import ACTION_A, ACTION_DOWN, ACTION_UP  # noqa: E402

TILES = [1] * (20 * 17)
PICSEAN = 3
REAPER_HITBOX = 0xEE   # 14x14 from (x, y), read live in room 56


def obs(hx, hy, rx, ry, hitbox=REAPER_HITBOX):
    reaper = {"slot": 7, "kind": 34, "x": rx, "y": ry, "hp": 120,
              "vx": 0, "vy": 0, "hitbox": hitbox}
    return {"x": hx, "y": hy, "hostiles": [reaper], "tiles": TILES,
            "room": 56, "class_id": PICSEAN}


def detour_beat(o, routed, elapsed=0):
    pilot.reset_pilot()
    pilot._dither["detour"] = 7
    beat = pilot._dither_detour(o, routed, elapsed)
    return beat, pilot._dither["detour"]


def main() -> int:
    results = []

    # 1. The contact test. Hero hurtbox at (86+5..86+11, 55+9..55+15).
    results.append(("the Reaper 7 px above, on the column, is too close",
                    pilot.detour_too_close(obs(86, 55, 86, 48), obs(86, 55, 86, 48)["hostiles"][0])))
    results.append(("the Reaper 30 px above is not",
                    not pilot.detour_too_close(obs(86, 78, 86, 48), obs(86, 78, 86, 48)["hostiles"][0])))
    # The Reaper's box ends at y + 14 = 62; the hurtbox starts at y + 9.
    # Margin 6: close while y + 9 - 6 < 62, i.e. y <= 58; clear from 59.
    edge = [pilot.detour_too_close(obs(86, y, 86, 48), obs(86, y, 86, 48)["hostiles"][0])
            for y in (58, 59)]
    results.append((f"the margin is DETOUR_CONTACT_MARGIN = {pilot.DETOUR_CONTACT_MARGIN} px "
                    f"(y 58 close, y 59 clear: {edge})", edge == [True, False]))

    # 2. The room-56 beat: the routed beat backs DOWN, away from the Reaper.
    beat, armed = detour_beat(obs(86, 55, 86, 48), ACTION_DOWN, elapsed=3)
    results.append((f"a detour beat with the Reaper on the hero keeps the retreat "
                    f"(got {beat:#04x})", beat == ACTION_DOWN))
    results.append(("and the detour stays armed", armed == 7))

    # 3. At range in the same lane the detour still fires (a held A).
    far = obs(86, 90, 86, 48)
    lane = pilot.hostile_firing_action(far, far["hostiles"][0], pilot.FIRE_RANGES[PICSEAN])
    beat, _ = detour_beat(far, ACTION_DOWN, elapsed=3)
    results.append((f"in a lane at 42 px the detour holds and fires (lane {lane:#04x}, "
                    f"got {beat:#04x})", lane == ACTION_UP and beat == ACTION_A))

    for label, ok in results:
        print(f"{'PASS' if ok else 'FAIL'} {label}")
    ok = all(ok for _, ok in results)
    print(f"[pilot-detour-contact] {'PASS' if ok else 'FAIL'} "
          f"{sum(ok for _, ok in results)}/{len(results)}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
