#!/usr/bin/env python3
"""Every first-phase Kilnback kill drops one guaranteed half-heart (#248).

Carmelo's design call: in the pack phase, each of the five Kilnback kills
must always drop a heart. PICKUP_HEART_HALF is the only heart pickup. The
drop sits beside the fallen body, on walkable floor, clear of the fire
pool the body leaves. The two half-hearts at the pack-to-kiln transform
are kept, so a full pack clear is worth 5 + 2 heals.

#2011 caps that: a boss fight drops at most BOSS_HEARTS_NORMAL hearts
(boss_hearts.h), so the kills past it, and then the transform pair, drop
nothing. test_boss_hearts.py pins the budget itself.

#527 phase-2 budget: at most CINDER_HEART_BUDGET hearts lie on the floor
at once. A drop past it stacks onto a floor heart (ai_data[2] extra heals)
instead of spawning a pickup, so the heal total stays 7, and a stacked heart
gives every heal it holds before it disappears.
"""
import re
from pathlib import Path

from test_boss_identity import PL, addr, enter_boss, put16
from test_cinder_phase_heal import (
    HP, entity_xy, footprint_walkable, heart_pickups, overlaps_fire,
)
from test_colossal_cinder import (
    CINDER_ALIVE, CINDER_PHASE, CINDER_X, CINDER_Y, clear_hostiles,
    keep_alive,
)

BUDGET = int(re.search(
    r"#define CINDER_HEART_BUDGET (\d+)",
    (Path(__file__).resolve().parent.parent / "src/game/cinder_big.h")
    .read_text()).group(1))
HEARTS = int(re.search(  # #2011: a boss fight's heart budget on Normal
    r"#define BOSS_HEARTS_NORMAL (\d+)",
    (Path(__file__).resolve().parent.parent / "src/game/boss_hearts.h")
    .read_text()).group(1))
STACK = 17 + 2                 # ai_data[2]: extra heals stacked on a heart
KILNBACKS = 5
MAX_HP = 23                    # entity.ai_data[6]: remembered max HP
NEAR = 48                      # the helper searches within 32px + a body
HEALS = min(HEARTS, KILNBACKS + 2)
CAMERA_X, CAMERA_Y = addr("_room_camera_x"), addr("_room_camera_y")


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
        assert live <= BUDGET, f"kill {kill}: {live} hearts > budget {BUDGET}"
        # One heal per kill (the transform pair may land on the same frame),
        # up to the fight's heart budget.
        assert (min(kill, HEARTS) <= heal_total(pb)
                <= min(HEARTS, kill + (2 if transform else 0))), (
            f"kill {kill}: heal total {heal_total(pb)}")
        if kill > HEARTS:
            assert not fresh and heal_total(pb) == HEARTS, (
                f"kill {kill}: a heart dropped past the fight's budget")
            continue
        if kill > BUDGET:
            # Past the budget the drop stacks; no new pickup appears.
            assert not fresh or transform, (
                f"kill {kill}: a heart spawned past the budget")
            continue
        if transform:
            # The last kill starts the metamorphosis, whose two transform
            # hearts can begin on the same frame as the kill heart. The kill
            # heart is the one beside the fallen body.
            fresh = [ep for ep in fresh
                     if abs(entity_xy(pb, ep)[0] - body[0]) <= NEAR
                     and abs(entity_xy(pb, ep)[1] - body[1]) <= NEAR]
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

    assert len(set(drops)) == len(drops), f"kill hearts stacked in place: {drops}"
    # The transform pair still adds two heals on top of the five kills.
    assert pb.memory[CINDER_PHASE] == 1, "pack did not begin metamorphosis"
    # The pair can follow the shared 40-frame boss-phase beat; wait for it,
    # but never past 60 frames, and still require exactly two heals.
    for _ in range(60):
        park_player(pb)
        keep_alive(pb, 1)
        if heal_total(pb) >= HEALS:
            break
    keep_alive(pb, 3)
    assert set(heart_pickups(pb)) >= known, "a kill heart vanished"
    assert len(heart_pickups(pb)) == min(BUDGET, HEALS), (
        f"expected {min(BUDGET, HEALS)} floor hearts, found "
        f"{len(heart_pickups(pb))}")
    assert heal_total(pb) == HEALS, (
        f"expected {HEALS} heals on the floor, found {heal_total(pb)}")

    # A stacked heart pays out every heal it holds, then disappears.
    ep = max(heart_pickups(pb), key=lambda e: pb.memory[e + STACK])
    held = 1 + pb.memory[ep + STACK]
    hx, hy = entity_xy(pb, ep)
    pb.memory[PL + 2] = 1                          # hp 1 of max 255
    hp0 = pb.memory[PL + 2]
    for _ in range(held + 30):
        clear_hostiles(pb)
        put16(pb, PL + 9, hx)
        put16(pb, PL + 11, hy)
        pb.tick()
        if not (pb.memory[ep + 1] & 1) or pb.memory[ep] != 3:
            break
    gained = pb.memory[PL + 2] - hp0
    assert gained == held, f"stacked heart held {held} heals, gave {gained}"
    assert ep not in heart_pickups(pb) or (hx, hy) != entity_xy(pb, ep), (
        "a spent stacked heart stayed on the floor")

    pb.stop(save=False)
    print(f"[cinder-kill-hearts] PASS {HEALS} heals (5 kills + transform pair, "
          f"budget {HEARTS}), "
          f"at most {BUDGET} floor hearts at {drops}; a {held}-heal stack "
          f"paid out in full")


if __name__ == "__main__":
    main()
