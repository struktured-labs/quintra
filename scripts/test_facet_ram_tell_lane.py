#!/usr/bin/env python3
"""A Facet Ram's rear shot leaves along the lane its tell showed (#1495).

The Ram announces its 6-damage rear shot with a blink and click when its
clock (ai_data[1]) reaches 14, and fires backwards along the facing it has
on the firing frame. On main a patrol turn that fell due in between swung
the shot onto a hero who had read the tell and stood on the flank: lane 5's
QA soak lost Sauran and Vespine stage-1 courts that way, 1-6 frames after
the turn. A turn due while a shot is announced now waits for the frame
after the shot.

Each trial spawns a Ram in an open court with its next turn falling due
inside the announce window (clock 16, turn timer 3..13), records its facing
at the tell, and checks the enemy shot it fires flies directly away from
that facing. Then the deferred turn must still happen right after the shot.
On main most trials turn in the window (three of four re-rolls pick a new
facing), so the mismatch count is the regression signal.
"""
from __future__ import annotations

from test_will_max import ENTITIES, ENTITY_SIZE, PLAYER, boot, clear_arena, put16
from test_wolfkin_longsword import spawn_foe

ENEMY_FACET_RAM = 33
ENT_PROJECTILE = 1
EF_PLAYER_PROJ = 0x10
TELL = 14
# dir8 facing -> (dx, dy); the shot flies (-dx, -dy).
FACE = {0: (0, -1), 2: (1, 0), 4: (0, 1), 6: (-1, 0)}
STATE, TIMER, CLOCK = 15, 16, 18   # entity_t.state, state_timer, ai_data[1]


def sign(v: int) -> int:
    v = v - 256 if v >= 128 else v
    return (v > 0) - (v < 0)


def enemy_shots(pb) -> dict[int, tuple[int, int]]:
    out = {}
    for i in range(32):
        e = ENTITIES + i * ENTITY_SIZE
        if pb.memory[e] == ENT_PROJECTILE and not pb.memory[e + 1] & EF_PLAYER_PROJ \
                and pb.memory[e + 1] & 0x01:
            out[e] = (sign(pb.memory[e + 10]), sign(pb.memory[e + 11]))
    return out


def trial(pb, facing: int, turn_in: int) -> dict:
    """One announced shot with a turn falling due `turn_in` frames out."""
    clear_arena(pb)
    # Hero in the far corner, Ram mid-court: its shot and walk never reach.
    put16(pb, PLAYER + 9, 8)
    put16(pb, PLAYER + 11, 16)
    ram = spawn_foe(pb, 80, 64, hp=60, eid=ENEMY_FACET_RAM)
    pb.memory[ram + STATE] = facing
    pb.memory[ram + TIMER] = turn_in
    pb.memory[ram + CLOCK] = TELL + 2
    before = set(enemy_shots(pb))
    tell_face = fire = None
    for frame in range(40):
        pb.tick(1)
        if pb.memory[ram + CLOCK] == TELL and tell_face is None:
            tell_face = pb.memory[ram + STATE] & 6
        shots = enemy_shots(pb)
        new = [v for e, v in shots.items() if e not in before]
        if new and fire is None:
            fire = dict(frame=frame, vel=new[0], face=pb.memory[ram + STATE] & 6)
            pb.tick(1)
            fire["timer_after"] = pb.memory[ram + TIMER]
            break
        before |= set(shots)
    return dict(tell_face=tell_face, fire=fire)


def test_shot_follows_the_told_lane():
    pb = boot(0)
    try:
        cases, wrong, deferred, expect_deferred = 0, [], 0, 0
        for facing in (0, 2, 4, 6):
            # 1: due the frame before the tell, so it turns first (not
            # deferred); 2: due on the tell frame, the window's first.
            for turn_in in (1, 2, 3, 6, 9, 12, 13):
                r = trial(pb, facing, turn_in)
                assert r["tell_face"] is not None, f"no tell ({facing}, {turn_in})"
                assert r["fire"] is not None, f"no shot ({facing}, {turn_in})"
                cases += 1
                fx, fy = FACE[r["tell_face"]]
                if r["fire"]["vel"] != (-fx, -fy):
                    wrong.append((facing, turn_in, r["tell_face"], r["fire"]))
                # The turn that fell due was deferred, not dropped: the frame
                # after the shot re-rolls it and starts a fresh patrol timer.
                if turn_in >= 2:
                    deferred += r["fire"]["timer_after"] >= 56
                    expect_deferred += 1
        assert not wrong, (f"{len(wrong)}/{cases} shots left along a lane the tell "
                           f"did not show: {wrong[:4]}")
        assert deferred == expect_deferred, f"only {deferred}/{expect_deferred} deferred turns happened after the shot"
    finally:
        pb.stop(save=False)


if __name__ == "__main__":
    test_shot_follows_the_told_lane()
    print("[facet-ram-tell] PASS the rear shot follows the told lane; the due turn waits one shot")
