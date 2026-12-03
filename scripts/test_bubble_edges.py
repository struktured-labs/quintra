#!/usr/bin/env python3
"""Live-ROM edges of the unkillable Bubble (issue #226 items 1 and 2).

1. No class's primary art kills it, and damage over time stops at 1 HP.
   (Every non-shot damage path floors at 1 HP by design; the only lethal
   path is combat_apply_player_shot_hit, which the Bubble guard precedes.)
2. A held melee art overlapping it plays the deflect flash/tick at most once
   per beat instead of on most frames, while a ranged shot still bounces
   back off it and is not despawned by the rejection.
"""

import re

from test_bubble_clear import (
    ENEMY_AUX_BUBBLE_IMMORTAL, ENEMY_BUBBLE, ENT_ENEMY, boot_room, poke_enemy,
    put16,
)
from test_will_max import ENTITIES, PLAYER, ROM, clear_arena, addr

ENTITY_SIZE = 28
EF_ON_SCREEN = 0x04
EF_PLAYER_PROJ = 0x10
ENT_PROJECTILE = 1
SFX_TICK = 10
QSTATUS_POISON = 1
HOLD = 90
# One tick per 12-frame beat, plus the first one.
TICK_LIMIT = HOLD // 12 + 1
CLASSES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")

NOI = ROM.with_suffix(".noi").read_text()


def noi_addr(name):
    match = re.search(r"DEF %s 0x([0-9A-Fa-f]+)" % re.escape(name), NOI)
    assert match, name
    return int(match.group(1), 16)


AIM = noi_addr("_player_aim_dir")
STATUS_KIND = noi_addr("_enemy_status_kind")
STATUS_TICKS = noi_addr("_enemy_status_ticks")
STATUS_ACTIVE = noi_addr("_status_enemy_active")
SFX_PLAY = addr("_sfx_play")
REJECT = noi_addr("_bubble_reject_hit")


def bubble_beside_hero(pb, slot=1, gap=14):
    clear_arena(pb)
    px = pb.memory[PLAYER + 9]
    py = pb.memory[PLAYER + 11]
    ep = poke_enemy(pb, slot, ENEMY_BUBBLE, px + gap, py, hp=6,
                    aux=ENEMY_AUX_BUBBLE_IMMORTAL)
    pb.memory[ep + 1] |= EF_ON_SCREEN
    return ep, px, py


def reversed_player_shot(pb):
    """A live player shot travelling west (away from the east-side Bubble)."""
    for slot in range(32):
        e = ENTITIES + slot * ENTITY_SIZE
        if pb.memory[e] != ENT_PROJECTILE or not pb.memory[e + 1] & 1:
            continue
        if not pb.memory[e + 1] & EF_PLAYER_PROJ:
            continue
        vx = pb.memory[e + 10]
        vx = vx - 256 if vx > 127 else vx
        if vx < 0:
            return True
    return False


def held_primary(class_id):
    pb = boot_room(class_id)
    ticks, rejects = [], [0]
    pb.hook_register(SFX_PLAY >> 16, SFX_PLAY & 0xFFFF,
                     lambda _c: ticks.append(pb.register_file.A), None)
    pb.hook_register(REJECT >> 16, REJECT & 0xFFFF,
                     lambda _c: rejects.__setitem__(0, rejects[0] + 1), None)
    try:
        ep, px, py = bubble_beside_hero(pb)
        bounced = False
        pb.button_press("a")
        for _ in range(HOLD):
            # Hold the Bubble still in the arc so every frame can overlap.
            put16(pb, ep + 3, px + 14)
            put16(pb, ep + 7, py)
            pb.memory[AIM] = 2
            pb.tick()
            bounced = bounced or reversed_player_shot(pb)
        pb.button_release("a")
        pb.tick(10)
        name = CLASSES[class_id]
        assert pb.memory[ep] == ENT_ENEMY and pb.memory[ep + 1] & 1, (
            f"{name} primary killed the unkillable Bubble")
        assert pb.memory[ep + 14] == 6, (
            f"{name} primary damaged the unkillable Bubble: "
            f"hp {pb.memory[ep + 14]}")
        assert rejects[0] >= 1, f"{name} primary never reached the Bubble"
        tick_count = ticks.count(SFX_TICK)
        assert 1 <= tick_count <= TICK_LIMIT, (
            f"{name}: {tick_count} deflect ticks in {HOLD} frames "
            f"({rejects[0]} rejections); limit {TICK_LIMIT}")
        return rejects[0], tick_count, bounced
    finally:
        pb.stop(save=False)


def poison_floor():
    pb = boot_room(0)
    try:
        ep, px, py = bubble_beside_hero(pb, slot=1, gap=48)
        pb.memory[ep + 14] = 3
        pb.memory[STATUS_KIND + 1] = QSTATUS_POISON
        pb.memory[STATUS_TICKS + 1] = 250
        pb.memory[STATUS_ACTIVE] = 1   # status_enemy_apply's gate
        low = 3
        for _ in range(600):
            pb.memory[STATUS_KIND + 1] = QSTATUS_POISON
            pb.memory[STATUS_ACTIVE] = 1
            if pb.memory[STATUS_TICKS + 1] < 20:
                pb.memory[STATUS_TICKS + 1] = 250
            pb.tick()
            low = min(low, pb.memory[ep + 14])
        assert pb.memory[ep] == ENT_ENEMY and pb.memory[ep + 1] & 1, (
            "poison killed the unkillable Bubble")
        assert low == 1, f"poison never ticked the Bubble down (low {low})"
        return low
    finally:
        pb.stop(save=False)


def main():
    results = [held_primary(c) for c in range(5)]
    # A ranged art must still bounce off the body: at least one class saw a
    # player shot reversed back toward the hero.
    assert any(bounced for _r, _t, bounced in results[1:]), (
        f"no ranged shot bounced off the Bubble: {results}")
    low = poison_floor()
    summary = ", ".join(
        f"{CLASSES[i]} {r} rejects/{t} ticks{' bounce' if b else ''}"
        for i, (r, t, b) in enumerate(results))
    print(f"[bubble-edges] PASS {summary}; poison floor hp={low}")


if __name__ == "__main__":
    main()
