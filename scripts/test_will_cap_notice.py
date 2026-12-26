#!/usr/bin/env python3
"""Raising the Will cap is announced, and the HUD digit starts at 0 (#208).

The HUD digit is the number of Will tiers stored: 0 at the start of a run,
with room to hold one. The Titan Glove, Tide Raft and Rift Hook each let
the hero hold one more. That used to happen silently; the window now says
WILL+1. The Rift Glass does not raise the cap and says nothing.

The window says A MAX once a gauge begun from empty is full. With more
tiers to hold it waits for the last one: the words would hide the bar while
the next tier fills (#1814).

The manual must describe the same thing: it used to say "You begin at
tier 1" beside a digit that reads 0.
"""
from pathlib import Path

from test_heart_hud import notice, spawn_heart
from loop_sync import LoopSync
from test_will_max import LEVEL_OFFSET, NOI, PLAYER, addr, boot, clear_arena

ROOT = Path(__file__).resolve().parent.parent
PICKUP_WAYGEAR = 22
WAYGEAR_OWNED = 44
WILL_UP = (80, 77, 81, 81, 95, 10)        # W I L L + 1
A_MAX = (84, 8, 87, 84, 66, 8)             # A _ M A X _
WILL_CHARGE = 42
WILL_MAX = 90
WIN = 0x9C00
SCREEN = addr("_loop_current_screen")
SCREEN_ROOM = 5
HUD_WILL_TIER = 123      # digit 0..4 composed with the mastery pips (#1683)
DIGIT_0_ROWS = (0, 0x70, 0x88, 0x88, 0x88, 0x88, 0x70, 0)
GEAR = ("Titan Glove", "Tide Raft", "Rift Hook", "Rift Glass")


def cap(pb):
    owned = pb.memory[PLAYER + WAYGEAR_OWNED]
    return 1 + (owned & 1) + ((owned >> 1) & 1) + ((owned >> 2) & 1)


SYNC = None


def grant(pb, gear):
    def put(p):
        ep = spawn_heart(p)               # a pickup under the hero's feet
        p.memory[ep + 17] = PICKUP_WAYGEAR
        p.memory[ep + 18] = gear
    # At a game-loop boundary: a PyBoy tick can end mid entity update, and
    # the resumed update then wrote a stale slot over the pickup (#760).
    SYNC.read(put)
    seen = False
    for frame in range(600):
        pb.memory[PLAYER + 15] = 200
        pb.memory[PLAYER + 2] = pb.memory[PLAYER + 1]
        # The claim ceremony and its dialog want A; tap it throughout.
        if frame % 20 == 10:
            pb.button("a")
        pb.tick()
        if notice(pb) == WILL_UP:
            seen = True
            break
    assert pb.memory[PLAYER + WAYGEAR_OWNED] & (1 << gear), (
        f"{GEAR[gear]} was not granted")
    return seen


def settle(pb):
    """Finish the claim ceremony and its dialog; let the notice lane clear."""
    for frame in range(480):
        pb.memory[PLAYER + 15] = 200
        if frame % 20 == 10:
            pb.button("a")
        pb.tick()
    assert pb.memory[SCREEN] == SCREEN_ROOM, (
        f"stuck on screen {pb.memory[SCREEN]} after a Waygear claim")


def main():
    manual = (ROOT / "docs/manual/content/the-hud.md").read_text()
    assert "You begin at tier 1" not in manual, (
        "the manual still says the Will digit begins at tier 1")
    assert "the digit reads 0" in manual and "WILL+1" in manual
    assert "A MAX" in manual, "the manual does not explain the A MAX notice"

    global SYNC
    pb = boot(0)
    SYNC = LoopSync(pb, NOI)
    clear_arena(pb)
    for _ in range(120):
        pb.memory[PLAYER + 15] = 200
        pb.tick()
    assert pb.memory[PLAYER + LEVEL_OFFSET] == 0 and cap(pb) == 1
    # Columns 0..4 are the digit; 6..7 hold the mastery pips.
    rows = tuple(pb.memory[0, 0x9000 + HUD_WILL_TIER * 16 + 2 * y] & 0xF8
                 for y in range(8))
    assert pb.memory[0, WIN + 12] == HUD_WILL_TIER and rows == DIGIT_0_ROWS, (
        f"the Will digit does not start at 0: tile {pb.memory[0, WIN + 12]} "
        f"rows {rows}")

    for gear in (0, 1, 2):
        before = cap(pb)
        assert grant(pb, gear), (
            f"{GEAR[gear]} raised the Will cap without saying WILL+1")
        assert cap(pb) == before + 1
        settle(pb)
    before = cap(pb)
    assert not grant(pb, 3), "Rift Glass said WILL+1 but does not raise the cap"
    assert cap(pb) == before == 4
    settle(pb)

    def bank(level):
        # One frame short of the next tier, A released: it banks on its own.
        pb.memory[PLAYER + LEVEL_OFFSET] = level
        pb.memory[PLAYER + WILL_CHARGE] = WILL_MAX + 30 * level - 1
        for _ in range(90):
            pb.memory[PLAYER + 15] = 200
            pb.tick()
            if notice(pb) == A_MAX:
                return True
            if pb.memory[PLAYER + LEVEL_OFFSET] == level + 1 and _ > 60:
                break
        assert pb.memory[PLAYER + LEVEL_OFFSET] == level + 1, (
            f"Will did not bank tier {level + 1}")
        return False

    pb.memory[PLAYER + LEVEL_OFFSET] = 0      # spent: a new gauge begins
    for _ in range(60):
        pb.memory[PLAYER + WILL_CHARGE] = 0
        pb.tick()
    for level in (0, 1, 2):
        assert not bank(level), (
            f"A MAX covered the bar with tier {level + 1} of 4 stored")
    assert bank(3), "a full gauge did not say A MAX"
    settle(pb)
    pb.memory[PLAYER + LEVEL_OFFSET] = 3
    assert not bank(3), "A MAX came again without a new gauge"
    pb.stop(save=False)
    print("[will-cap-notice] PASS digit starts at 0 with cap 1; Glove, Raft "
          "and Hook each say WILL+1 (cap 4); Glass stays quiet; a full gauge "
          "says A MAX; manual agrees")


if __name__ == "__main__":
    main()
