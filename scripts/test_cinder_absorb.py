#!/usr/bin/env python3
"""Late-fight Cinder Rex armor must be readable, and never silently ignore hits.

Carmelo's Vespine death in Ember Depths felt like the boss "absorbed hits
near the end." Live probes showed this is authored invulnerability, not a
dropped-damage bug:

  * Only the 15x13 head/vent is a weak point, and only while the vent is
    open. Body shots die with SPR_FX_IMPACT and the metallic armor clink
    (cinder_armor_clink), never the SFX_HIT damage crunch.
  * At 40 HP, Rex splits into five fire husks for a full invuln reprise
    (now 64 frames). Every colliding shot is consumed; HP does not move.
  * Large-boss per-hit damage is clamped to 3 on Normal (5 on Easy), so
    a 12- or 20-damage volley still only chips 3.

This contract locks the readable reject (spark counter), the shortened
late split, the vent-only damage window, the damage cap, and Vespine
Bramble (B tap; replaced the old Swarm) / a MAX volley on both the closed
husks and the open head. Which sound and flash each outcome gets is locked
by test_cinder_hit_feedback.py.
"""
from test_boss_identity import EN, PL, addr, enter_boss, land_every_hit, put16
from test_colossal_cinder import (
    CINDER_ACTIVE, CINDER_DAMAGE_OPEN, CINDER_PHASE, CINDER_PATTERN,
    CINDER_TIMER, CINDER_X, CINDER_Y, keep_alive, clear_hostiles,
    place_player_shot,
)
from test_will_max import boot
from test_boss_identity import RS, TM, LARGE, WORLD_W, WORLD_H, CAMERA_X, CAMERA_Y
from quintra_vignettes import mute_vignettes
from quintra_topology import STAGE_BOSS_ROOM, STAGE_START, dungeon_direction
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
ENTITY_SIZE = 28
HP, FLAGS, DMG = 14, 1, 26
STAGE, ROOM_W = 2, 20
SPARKS = addr("_cinder_armor_sparks")
CINDER_BOSS = addr("_cinder_boss_index")
CASTS = addr("_magic_casts")
TAP_CD = addr("_magic_tap_cd")
PL_MP = 4
SCREEN = addr("_loop_current_screen")
STATUS_KIND = addr("_enemy_status_kind")
STATUS_TICKS = addr("_enemy_status_ticks")
NORMAL_CAP = 3
PHASE3_MAX = 72   # authored 64, plus a few frames of settle
QSTATUS_POISON = 1


def u16(pb, a):
    return pb.memory[a] | (pb.memory[a + 1] << 8)


def rex_body_box(pb):
    cam_x, cam_y = pb.memory[CAMERA_X], pb.memory[CAMERA_Y]
    xs, ys = [], []
    for i in range(16, 40):
        y = pb.memory[0xFE00 + i * 4]
        x = pb.memory[0xFE00 + i * 4 + 1]
        if y and x:
            xs.append(x - 8 + cam_x)
            ys.append(y - 16 + cam_y)
    assert xs, "Rex body is not on screen"
    return min(xs), min(ys), max(xs) + 8, max(ys) + 8


def to_rex(pb, boss, hp=80):
    pb.memory[PL + 1] = pb.memory[PL + 2] = 255
    pb.memory[PL + 15] = 255
    pb.memory[boss + HP] = 120
    for _ in range(400):
        keep_alive(pb, 1)
        if pb.memory[CINDER_PHASE] == 2:
            break
    assert pb.memory[CINDER_PHASE] == 2, "Cinder Rex did not unfold"
    pb.memory[boss + HP] = hp
    keep_alive(pb, 2)


def fire_shot(pb, boss, x, y, damage=12, timer=None, pattern=1, hp=None,
              retarget_head=False):
    if hp is not None:
        pb.memory[boss + HP] = hp
    if timer is not None:
        pb.memory[CINDER_TIMER] = timer
        pb.memory[CINDER_PATTERN] = pattern
    clear_hostiles(pb)
    if timer is not None:
        pb.memory[CINDER_TIMER] = timer
        pb.memory[CINDER_PATTERN] = pattern
    if hp is not None:
        pb.memory[boss + HP] = hp
    if retarget_head:
        # One tick lets Rex finish a facing/anchor swap after we poke the timer.
        pb.memory[PL + 15] = 255
        keep_alive(pb, 1)
        if timer is not None:
            pb.memory[CINDER_TIMER] = timer
            pb.memory[CINDER_PATTERN] = pattern
        x = u16(pb, boss + 3) + 2
        y = u16(pb, boss + 7) + 2
    before_hp = pb.memory[boss + HP]
    before_sparks = pb.memory[SPARKS]
    shot = place_player_shot(pb, x, y)
    pb.memory[shot + DMG] = damage
    pb.memory[PL + 15] = 255
    keep_alive(pb, 2)
    return {
        "dhp": before_hp - pb.memory[boss + HP],
        "shot_live": bool(pb.memory[shot + FLAGS] & 1),
        "sparks": (pb.memory[SPARKS] - before_sparks) & 255,
        "open": pb.memory[CINDER_DAMAGE_OPEN],
        "phase": pb.memory[CINDER_PHASE],
        "on": bool(pb.memory[boss + FLAGS] & 4),
        "hp": pb.memory[boss + HP],
    }


def warp_to_cinder(pb):
    target = STAGE_BOSS_ROOM[STAGE]
    pb.memory[RS + 1] = target - 1
    pb.memory[RS + 11] = STAGE
    pb.memory[RS + 6] = 0xFF
    pb.memory[LARGE] = 0
    pb.memory[WORLD_W], pb.memory[WORLD_H] = 160, 136
    pb.memory[CAMERA_X] = pb.memory[CAMERA_Y] = 0
    pb.memory[0xFF43] = pb.memory[0xFF42] = 0
    put16(pb, RS + 23, 1 << STAGE)
    pb.memory[RS + 27] = (1 << 0) | (1 << 3) | (1 << 6) | (1 << 7)
    pb.memory[RS + 28] |= (1 << 2) | (1 << 7)
    for i in range(32):
        ep = EN + i * ENTITY_SIZE
        if pb.memory[ep] == 2:
            pb.memory[ep] = pb.memory[ep + 1] = 0
    source_local = target - 1 - STAGE_START[STAGE]
    target_local = target - STAGE_START[STAGE]
    direction = dungeon_direction(source_local, target_local)
    for tx, ty in {
        0: ((9, 0), (10, 0)), 1: ((19, 8), (19, 9)),
        2: ((9, 16), (10, 16)), 3: ((0, 8), (0, 9)),
    }[direction]:
        pb.memory[TM + ty * ROOM_W + tx] = 3
    x, y = {0: (72, 0), 1: (144, 60), 2: (72, 120), 3: (0, 60)}[direction]
    put16(pb, PL + 9, x)
    put16(pb, PL + 11, y)
    for _ in range(80):
        pb.tick()
        if pb.memory[RS + 1] == target:
            break
    assert pb.memory[RS + 1] == target, "could not enter Ember boss"
    for _ in range(60):
        pb.tick()
    boss = None
    for i in range(32):
        ep = EN + i * ENTITY_SIZE
        if pb.memory[ep] == 2 and pb.memory[ep + 17] == 1 and pb.memory[ep + 20] & 1:
            boss = ep
            break
    assert boss is not None and pb.memory[CINDER_ACTIVE] == 1
    # The boss latches its max HP (ai_data[6]) on its first tick, and the
    # Kilnback split reads that max. Callers poke HP next, so wait for the
    # latch instead of trusting a fixed frame count after room entry.
    for _ in range(60):
        if pb.memory[boss + 23]:
            break
        pb.tick()
    assert pb.memory[boss + 23], "Ember boss never latched its max HP"
    # Drive the authored 240-HP fight with every hit landing; Normal trims
    # both (#661), which test_boss_identity.py pins.
    pb.memory[boss + HP] = pb.memory[boss + 23] = 240
    land_every_hit(pb)
    pb.memory[PL + 1] = pb.memory[PL + 2] = 255
    pb.memory[PL + 15] = 255
    return boss


def test_windows_and_cap():
    pb, boss = enter_boss(2, keep_open=True, authored_hp=240)
    to_rex(pb, boss, 80)
    x0, y0, x1, y1 = rex_body_box(pb)
    ax, ay = u16(pb, boss + 3), u16(pb, boss + 7)
    tail_x, tail_y = x0 + 4, y0 + 14
    head_x, head_y = ax + 2, ay + 2

    closed_tail = fire_shot(pb, boss, tail_x, tail_y, timer=50, hp=80)
    closed_head = fire_shot(pb, boss, head_x, head_y, timer=50, hp=80)
    assert closed_tail["dhp"] == 0 and not closed_tail["shot_live"], closed_tail
    assert closed_head["dhp"] == 0 and not closed_head["shot_live"], closed_head
    assert closed_tail["sparks"] >= 1 and closed_head["sparks"] >= 1, (
        f"closed armor rejected a shot without a spark counter tick: "
        f"tail={closed_tail} head={closed_head}")

    open_tail = fire_shot(pb, boss, tail_x, tail_y, timer=130, hp=80)
    assert open_tail["dhp"] == 0 and not open_tail["shot_live"], open_tail
    assert open_tail["open"] == 1 and open_tail["sparks"] >= 1, open_tail

    open_head = fire_shot(pb, boss, head_x, head_y, damage=12, timer=130, hp=80, retarget_head=True)
    assert open_head["open"] == 1 and open_head["dhp"] == NORMAL_CAP, open_head
    assert not open_head["shot_live"]

    chip = fire_shot(pb, boss, head_x, head_y, damage=1, timer=130, hp=80, retarget_head=True)
    assert chip["dhp"] == 1, chip
    capped = fire_shot(pb, boss, head_x, head_y, damage=20, timer=130, hp=80, retarget_head=True)
    assert capped["dhp"] == NORMAL_CAP, capped

    # Late split: every husk shot is a readable reject, and the reprise is brief.
    pb.memory[boss + HP] = 40
    for _ in range(80):
        keep_alive(pb, 1)
        if pb.memory[CINDER_PHASE] == 3:
            break
    assert pb.memory[CINDER_PHASE] == 3, "critical Rex did not split"
    assert pb.memory[CINDER_DAMAGE_OPEN] == 0
    assert not (pb.memory[boss + FLAGS] & 4)
    start = pb.memory[CINDER_TIMER]
    sparks = 0
    for i in range(5):
        if pb.memory[CINDER_PHASE] != 3:
            break
        r = fire_shot(pb, boss, pb.memory[CINDER_X + i] + 5,
                      pb.memory[CINDER_Y + i] + 5, hp=40)
        assert r["dhp"] == 0 and not r["shot_live"], r
        sparks += r["sparks"]
    assert sparks >= 1, "phase-3 husks consumed shots without an armor spark"
    # Finish the reprise and confirm it does not linger toward the old 96f.
    frames = 0
    while pb.memory[CINDER_PHASE] == 3:
        keep_alive(pb, 1)
        frames += 1
        assert frames < PHASE3_MAX, (
            f"phase 3 lasted {start}+{frames} frames, expected under {PHASE3_MAX}")
    assert pb.memory[CINDER_PHASE] == 2

    # After recombine, the open head window still works at low HP.
    ax, ay = u16(pb, boss + 3), u16(pb, boss + 7)
    low = fire_shot(pb, boss, ax + 2, ay + 2, damage=12, timer=130, hp=40, retarget_head=True)
    assert low["dhp"] == NORMAL_CAP, low

    pb.stop(save=False)
    print("[cinder-absorb] PASS windows, cap, sparks, short late split")


def test_vespine_swarm_closed_and_recombine():
    # Vespine is class 4. boot() requires the intro mute sitecustomize.
    pb = boot(4)
    mute_vignettes(pb, ROM)
    assert pb.memory[SCREEN] == 5 and pb.memory[PL] == 4
    boss = warp_to_cinder(pb)
    to_rex(pb, boss, 80)
    ax, ay = u16(pb, boss + 3), u16(pb, boss + 7)
    put16(pb, PL + 9, max(8, ax - 24))
    put16(pb, PL + 11, max(8, ay - 8))
    pb.memory[PL + 13] = 1

    # Bramble (Vespine's B tap) against a closed body: no HP change, but
    # the spell still casts.
    pb.memory[CINDER_PATTERN] = 1
    pb.memory[CINDER_TIMER] = 40
    hp0 = pb.memory[boss + HP]
    pb.memory[PL + PL_MP] = 9
    pb.memory[TAP_CD] = 0
    casts0 = pb.memory[CASTS]
    pb.button_press("b")
    keep_alive(pb, 4)
    pb.button_release("b")
    for _ in range(24):
        pb.memory[CINDER_TIMER] = 40
        pb.memory[CINDER_PATTERN] = 1
        pb.memory[PL + 15] = 255
        keep_alive(pb, 1)
    assert pb.memory[CASTS] != casts0, "Vespine Bramble did not cast"
    assert pb.memory[boss + HP] == hp0, (
        f"Bramble damaged a closed Rex: {hp0}->{pb.memory[boss + HP]}")

    # Late split rejects Bramble too.
    pb.memory[boss + HP] = 40
    for _ in range(80):
        keep_alive(pb, 1)
        if pb.memory[CINDER_PHASE] == 3:
            break
    assert pb.memory[CINDER_PHASE] == 3
    hp0 = pb.memory[boss + HP]
    pb.memory[PL + PL_MP] = 9
    pb.memory[TAP_CD] = 0
    pb.button_press("b")
    keep_alive(pb, 4)
    pb.button_release("b")
    for _ in range(20):
        if pb.memory[CINDER_PHASE] != 3:
            break
        pb.memory[PL + 15] = 255
        keep_alive(pb, 1)
    assert pb.memory[boss + HP] == hp0, (
        f"Bramble damaged phase-3 husks: {hp0}->{pb.memory[boss + HP]}")

    # After recombine, an open-head shot still deals the cap (sanity for Vespine).
    while pb.memory[CINDER_PHASE] == 3:
        keep_alive(pb, 1)
    ax, ay = u16(pb, boss + 3), u16(pb, boss + 7)
    r = fire_shot(pb, boss, ax + 2, ay + 2, damage=12, timer=130, hp=40, retarget_head=True)
    assert r["dhp"] == NORMAL_CAP, r

    pb.stop(save=False)
    print("[cinder-absorb] PASS Vespine Bramble on closed Rex and phase-3 husks")


def test_poison_pauses_on_closed_rex():
    """Poison/Burn must not chip Rex during authored invuln, then resume."""
    # status_tick only commits every 8 frames, and Poison chips when the
    # post-decrement timer is a multiple of 8, so 33 is one beat from a hit.
    # Poke status_enemy_active too: room_tick skips the banked scan until
    # status_enemy_apply has set that flag.
    pb, boss = enter_boss(2, keep_open=True, authored_hp=240)
    to_rex(pb, boss, 80)
    idx = (boss - EN) // ENTITY_SIZE
    assert pb.memory[CINDER_BOSS] == idx, (
        f"cinder boss index drifted: sym={pb.memory[CINDER_BOSS]} calc={idx}")
    pkind = addr("_player_status_kind")
    pticks = addr("_player_status_ticks")
    enemy_active = addr("_status_enemy_active")

    def drive_status(frames, timer):
        # Let Rex's vent flag follow the poked timer before poison is armed.
        # The status clock lags the frame count in this room, so its phase
        # drifts with unrelated per-frame work; without this a commit can
        # land on the first frame while the previous open/closed state still
        # holds (seen after the #314 boss bar shifted the phase).
        for _ in range(4):
            pb.memory[CINDER_TIMER] = timer
            pb.memory[CINDER_PATTERN] = 1
            pb.memory[PL + 15] = 255
            pb.tick()
        pb.memory[pkind] = 0
        pb.memory[pticks] = 0
        pb.memory[PL + 2] = 255
        pb.memory[PL + 15] = 255
        pb.memory[STATUS_KIND + idx] = QSTATUS_POISON
        pb.memory[STATUS_TICKS + idx] = 33
        # status_tick is skipped unless this flag is set (status_enemy_apply).
        pb.memory[enemy_active] = 1
        pb.memory[boss + HP] = 80
        for _ in range(frames):
            pb.memory[CINDER_TIMER] = timer
            pb.memory[CINDER_PATTERN] = 1
            pb.memory[PL + 15] = 255
            pb.tick()
        return pb.memory[boss + HP], pb.memory[STATUS_TICKS + idx]

    closed_hp, closed_ticks = drive_status(24, 40)
    assert closed_hp == 80, f"poison chipped a closed Rex: hp={closed_hp}"
    assert closed_ticks < 33, f"poison timer did not run while closed: {closed_ticks}"
    open_hp, open_ticks = drive_status(24, 130)
    assert open_hp < 80, (
        f"poison did not resume on an open vent: hp={open_hp} ticks={open_ticks} "
        f"kind={pb.memory[STATUS_KIND+idx]} open={pb.memory[CINDER_DAMAGE_OPEN]} "
        f"on={pb.memory[boss+FLAGS]&4}")
    pb.memory[STATUS_KIND + idx] = 0
    pb.memory[STATUS_TICKS + idx] = 0
    print("[cinder-absorb] PASS poison pauses on a closed vent, resumes open")


def main():
    test_windows_and_cap()
    test_poison_pauses_on_closed_rex()
    test_vespine_swarm_closed_and_recombine()
    print("[cinder-absorb] PASS")


if __name__ == "__main__":
    main()
