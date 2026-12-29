#!/usr/bin/env python3
"""#2011: One half-heart at the third Kilnback, one at the transform.

Leave both uncollected during the transform. Check the kill drop clears the
fire pool, the transform drop gets its own seat, and neither stacks heals.
"""
from test_boss_identity import PL, addr, enter_boss, put16
from test_cinder_phase_heal import (
    HP, entity_xy, footprint_walkable, heart_pickups, overlaps_fire,
)
from test_colossal_cinder import (
    CINDER_ALIVE, CINDER_PHASE, CINDER_X, CINDER_Y, clear_hostiles,
    keep_alive,
)

STACK = 17 + 2                 # ai_data[2]: extra heals stacked on a heart
KILNBACKS = 5
MAX_HP = 23                    # entity.ai_data[6]: remembered max HP
NEAR = 48                      # the helper searches within 32px + a body


def park_player(pb):
    # Bottom-left corner, away from every start seat, so no drop is
    # collected (or magnetised) before it is counted.
    put16(pb, PL + 9, 8)
    put16(pb, PL + 11, 112)
    pb.memory[PL + 1] = pb.memory[PL + 2] = 255
    pb.memory[PL + 15] = 255


def heal_total(pb):
    return sum(1 + pb.memory[ep + STACK] for ep in heart_pickups(pb))


def main():
    pb, boss = enter_boss(2, keep_open=True, authored_hp=240)
    assert pb.memory[CINDER_PHASE] == 0, "Cinder fight did not start in pack phase"
    assert pb.memory[CINDER_ALIVE] == KILNBACKS
    park_player(pb)
    clear_hostiles(pb)
    keep_alive(pb, 2)
    assert not heart_pickups(pb), "hearts on the floor before any kill"

    max_hp = pb.memory[boss + MAX_HP]
    assert max_hp == 240, f"boss max HP changed: {max_hp}"
    # The pack spans the top quarter of the bar since the Kiln King (#1480).
    step = (max_hp - (max_hp - (max_hp >> 2))) // KILNBACKS
    known, drops = set(), []
    for kill in range(1, KILNBACKS + 1):
        fallen = KILNBACKS - kill
        park_player(pb)
        clear_hostiles(pb)
        # One Kilnback's worth of HP: exactly one component dies.
        pb.memory[boss + HP] = max_hp - step * kill
        # The last kill crosses 3/4 HP, where the shared boss-phase beat
        # holds the fight for 40 frames before the body falls.
        for _ in range(80):
            park_player(pb)
            body = pb.memory[CINDER_X + fallen], pb.memory[CINDER_Y + fallen]
            keep_alive(pb, 1)
            if pb.memory[CINDER_ALIVE] == fallen or pb.memory[CINDER_PHASE] == 1:
                break
        assert pb.memory[CINDER_ALIVE] == fallen or pb.memory[CINDER_PHASE] == 1, (
            f"kill {kill}: alive={pb.memory[CINDER_ALIVE]}")
        fresh = [ep for ep in heart_pickups(pb) if ep not in known]
        transform = pb.memory[CINDER_PHASE] == 1
        live = len(heart_pickups(pb))
        assert live <= 2 and heal_total(pb) == live, "unexpected stacked or extra heart"
        if kill != 3:
            assert live == int(kill > 3) or (transform and live == 2), (
                f"kill {kill}: unexpected live count {live}")
            continue
        assert len(fresh) == 1, (
            f"kill {kill}: expected exactly one new half-heart, got "
            f"{[entity_xy(pb, ep) for ep in fresh]}")
        x, y = entity_xy(pb, fresh[0])
        assert abs(x - body[0]) <= NEAR and abs(y - body[1]) <= NEAR, (
            f"kill {kill}: heart at {(x, y)} is not near the body at {body}")
        assert footprint_walkable(pb, x, y), (
            f"kill {kill}: heart at {(x, y)} is not on walkable floor")
        assert not overlaps_fire(pb, x, y), (
            f"kill {kill}: heart at {(x, y)} sits in a fire pool")
        known.add(fresh[0])
        drops.append((x, y))

    assert len(drops) == 1
    assert pb.memory[CINDER_PHASE] == 1, "pack did not begin metamorphosis"
    # The drop can follow the shared 40-frame boss-phase beat; wait for it,
    # but never past 60 frames, and still require exactly two heals.
    for _ in range(60):
        park_player(pb)
        keep_alive(pb, 1)
        if heal_total(pb) >= 2:
            break
    keep_alive(pb, 3)
    assert set(heart_pickups(pb)) >= known, "a kill heart vanished"
    assert len(heart_pickups(pb)) == heal_total(pb) == 2
    assert len({entity_xy(pb, ep) for ep in heart_pickups(pb)}) == 2
    assert pb.memory[addr("_boss_hearts_left")] == 0
    pb.stop(save=False)
    print("[cinder-kill-hearts] PASS one midway drop and one transform drop")


if __name__ == "__main__":
    main()
