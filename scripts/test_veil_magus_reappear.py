#!/usr/bin/env python3
"""A Veil Magus reappears only where its own spawn rule would place it.

The beta109 QA sweep (stages 4-7, Normal) flagged enemy_in_wall on Veil Magi
in four tasks: in stage-6 court room 116 (all three run seeds) it stood at
(28, 11) with its figure over a pillar, and in stage-7 room 173 against the
border wall. enemy_spawn_position_clear places every id from Facet Ram on
(the Magus included) by the hero's pose test, room_player_position_clear,
but veil_magus_tick accepted a reappear spot after one probe at
(nx + 4, ny + 4). It now uses the spawn rule.

The test loads the stage-6 court state (room 116, Normal Picsean), holds the
hero still at full HP, and every few frames sends the Magus back to its
vanished phase (ai_data[2] = 2, timer due), so the cart's own reappear
search runs about once per FORCE_EVERY frames. Every reappear pose is
checked against qa_sweep.ground_pose_blocked, the Python mirror of
room_player_position_clear. On beta109 258 of 750 reappears fail it
(34%), at (28, 11) among them; with the spawn rule 0 of 740 do.

  uv run --with "pyboy==2.7.0" python scripts/test_veil_magus_reappear.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from qa_sweep import ground_pose_blocked  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

STATE = ROOT / "tmp/stage-states/quintra-stage-06-court-picsean.pyboy"
ROM = ROOT / "rom/working/quintra.gbc"
FRAMES = 3000
FORCE_EVERY = 4
MIN_REAPPEARS = 300     # fixture check: the forced blinks really reappear
ENEMY_VEIL_MAGUS = 35
LIMBO = (80, 200)       # where a vanished Magus waits


def main() -> int:
    env = QuintraPyBoyEnv(ROM)
    env.load_state(STATE)
    mem = env.pb.memory
    ents, player = env.addrs["_entities"], env.addrs["_player"]
    last: dict[int, tuple] = {}
    reappears, bad = 0, []
    room = None
    prev_tiles = None
    for frame in range(FRAMES):
        mem[player + 2] = mem[player + 1]           # hp = hp_max
        obs = env.observe()
        room = room if room is not None else obs["room"]
        if obs["room"] != room:
            print(f"FAIL the hero left room {room} (now {obs['room']})")
            return 1
        tiles = obs.get("world_tiles") or []
        tw = (obs.get("world_width") or 160) // 8
        th = (obs.get("world_height") or 136) // 8
        for slot in range(32):
            b = ents + slot * 28
            if mem[b] != 2 or not mem[b + 1] & 1 or mem[b + 17] != ENEMY_VEIL_MAGUS:
                continue
            pose = (mem[b + 3] | mem[b + 4] << 8, mem[b + 7] | mem[b + 8] << 8)
            was = last.get(slot)
            last[slot] = pose
            if was == LIMBO and pose != LIMBO:
                reappears += 1
                blocked = ground_pose_blocked(tiles, tw, th, *pose)
                # The court's switch cells cycle 19 -> 33 -> 0: a reappear in
                # the very tick a cell flips was judged on the tiles before
                # the flip (#1279 met it at f2709, (33, 70)), so a pose clear
                # on either side of the tick is the cart's rule holding.
                if blocked is not None and prev_tiles is not None and \
                        ground_pose_blocked(prev_tiles, tw, th, *pose) is None:
                    blocked = None
                if blocked is not None:
                    bad.append((frame, slot, pose, blocked))
            if frame % FORCE_EVERY == 0 and pose != LIMBO:
                # The vanish the cart does after its bolt: limbo, phase 2,
                # its 30-frame wait already spent.
                for i, v in enumerate((LIMBO[0], 0, 0, 0, LIMBO[1], 0)):
                    mem[b + 3 + i] = v
                mem[b + 1] &= ~0x04 & 0xFF
                mem[b + 18], mem[b + 19] = 29, 2
                last[slot] = LIMBO
        prev_tiles = tiles
        env.pb.tick()
    env.pb.stop(save=False)
    print(f"[veil-magus] room {room}: {reappears} reappears in {FRAMES} frames")
    failures = 0
    if reappears < MIN_REAPPEARS:
        print(f"  FAIL fewer than {MIN_REAPPEARS} reappears (fixture check)")
        failures += 1
    for frame, slot, pose, tile in bad[:5]:
        print(f"  FAIL f{frame} slot {slot} reappears at {pose}: tile {tile} "
              "under the spawn rule's probes")
    failures += len(bad)
    if failures:
        print(f"[veil-magus] FAIL {failures}")
        return 1
    print("[veil-magus] PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
