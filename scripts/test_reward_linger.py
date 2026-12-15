#!/usr/bin/env python3
"""#1264: puzzle and drop rewards stay long enough to walk back to.

Carmelo (beta115): "some puzzles I dont even have time to exit the center of
them back to where the reward is." A puzzle's reward (one Pack tool charge)
used the item clock, state_timer 255, about 4 s; ordinary drops 240.

Two arms on a real stage-1 Waystone, solved by its note phrase:
  puzzle  the tool charge spawned on the solve carries the visit-persist
          mark and is still there 1,200 frames later (old clock: gone by
          about 255 passes).
  clock   the same pickup, its persist mark cleared and given an ordinary
          drop's 240, lives at least 470 frames: pickup_update now counts
          every other pass, so 240 lasts 480 passes (was 240).
The 24-second secret-vault clock is test_sanctuary_secret_return's.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow python scripts/test_reward_linger.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_puzzles as tp  # noqa: E402

PICKUP_ITEM = 3
PERSIST = 0x40          # PICKUP_VISIT_PERSIST_MARK
TOOLS = (22, 23, 24)    # the Pack tool charges a puzzle pays
WAIT = 1200
DROP_FRAMES_MIN = 470   # 240 counted every other pass, less slack


def tool_rewards(pb):
    out = []
    for i in range(32):
        ep = tp.EN + i * 28
        if (pb.memory[ep] == 3 and pb.memory[ep + 1] & 1
                and pb.memory[ep + 17] == PICKUP_ITEM
                and pb.memory[ep + 18] in TOOLS):
            out.append(ep)
    return out


def prep(pb):
    """test_puzzles' Waystone prep: park one guard far off, full hearts."""
    guards = tp.active_hostiles(pb)
    tp.clear_hostiles(pb)
    if guards:
        ep = tp.EN + guards[0] * 28
        pb.memory[ep] = 2
        pb.memory[ep + 1] = 0x01
        tp.put16(pb, ep + 3, 8)
        tp.put16(pb, ep + 7, 200)
        pb.memory[ep + 10] = pb.memory[ep + 11] = 0
    pb.memory[tp.PL + 15] = 0
    pb.memory[tp.PL + 2] = 14
    tp.step_off(pb)
    tp.wait_rune_flash(pb)


def main():
    pb, addrs = tp.load_rune_room(0, "waystone")
    notes = tp.find_rune_plates(pb)
    assert notes, "stage-1 Waystone has no note plates"
    before = set(tool_rewards(pb))
    prep(pb)
    tp.solve_runes(pb, notes)
    assert not pb.memory[addrs["_room_puzzle_locked"]], "the Waystone did not solve"
    new = [ep for ep in tool_rewards(pb) if ep not in before]
    assert new, "solving the Waystone paid no tool charge"
    ep = new[0]
    # Keep the hero off the reward so it is not collected.
    tp.put16(pb, tp.PL + 9, 16)
    tp.put16(pb, tp.PL + 11, 24)
    room = pb.memory[tp.RS + 1]
    mark = pb.memory[ep + 24]
    for _ in range(WAIT):
        pb.memory[tp.PL + 15] = 60
        pb.tick()
    alive = pb.memory[ep] == 3 and pb.memory[ep + 1] & 1 and pb.memory[ep + 18] in TOOLS
    assert pb.memory[tp.RS + 1] == room, "the hero left the room during the wait"
    assert mark & PERSIST, f"the puzzle reward is on a clock (ai_data[7] {mark:#04x})"
    assert alive, f"the puzzle reward despawned within {WAIT} frames"

    # Clock arm: the same pickup as an ordinary timed drop.
    pb.memory[ep + 24] &= ~PERSIST & 0xFF
    pb.memory[ep + 16] = 240
    life = 0
    while pb.memory[ep] == 3 and pb.memory[ep + 1] & 1 and life < 2000:
        pb.memory[tp.PL + 15] = 60
        pb.tick()
        life += 1
    pb.stop(save=False)
    assert life < 2000, "a 240 drop clock never expired"
    assert life >= DROP_FRAMES_MIN, f"a 240 drop clock lasted only {life} frames"
    print(f"[reward-linger] PASS the Waystone's tool charge is visit-persistent and "
          f"still there after {WAIT} frames; a 240 drop clock lasts {life} frames")


if __name__ == "__main__":
    main()
