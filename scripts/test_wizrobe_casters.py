#!/usr/bin/env python3
"""#1279: the wizrobe casters' energy wave, reactive ring and on-screen blink.

Hex Walker (blue) wave:
  speed    the wave moves 5 px a frame per axis, with the beam-head tile and
           a trail segment one step behind it;
  lane     the lane is locked when the tell starts: a hero who walks across
           it during the tell does not drag the shot along;
  dodge    a hero standing on the lane at 24, 48 and 80 px is hit; one who
           holds a perpendicular direction from the tell's start at SPD 4 is
           not (CONTROL: the same distances standing still are hit).
Ring (both casters, Hex Walker 2 damage, Veil Magus 1):
  near     a hero within 20 px arms it; it hits once and pops once (the pop
           SFX called once);
  reach    a hit on the caster with the hero within 32 px arms it: at 26 px
           (inside 28) it hits, at 31 px (outside) it does not;
  range    a hero 40 px away, struck or not, never arms it;
  cooldown a hero who stays close is not ringed again for 120 frames.
Veil Magus (red) blink, in a scrolled room with the camera moved:
  every teleport lands inside the camera view, except about 1 in 11 that
  may land off-screen, and never two off-screen in a row; every 2-4 cycles
  it lingers ~60 frames after its bolt, and never more often.

    PYTHONPATH=scripts/quintra_sitecustomize uv run --with "pyboy==2.7.0" \\
        python scripts/test_wizrobe_casters.py
"""
from __future__ import annotations

import sys

from quintra_new_monsters import (
    boot, spawn_arena, poke_enemy, pos, put16, addr, ENTITIES, PLAYER,
    TILEMAP, ENEMY_VEIL_MAGUS, ENEMY_HEX_WALKER, ENTITY_SIZE,
    OFF_X, OFF_Y, OFF_HP, OFF_AI1, OFF_AI2,
)
from test_will_max import ROM

OFF_SPRITE, OFF_VX, OFF_VY = 12, 10, 11
OFF_AUX = 17 + 6
OFF_RING = 17 + 5                    # ai_data[5]: the ring step
PROJ_AUX_HEX_WAVE = 0xE2
SPR_FX_BEAM_HEAD, SPR_FX_BEAM_TAIL = 158, 159
CFX_WAVE_HEAD, CFX_WAVE_TRAIL = 26, 27   # #1304's art, while loaded
HEX_WALK = 48
RING_COOLDOWN = 120
CAM_X, CAM_Y = addr("_room_camera_x"), addr("_room_camera_y")
WIDE_EXT, WIDE_BOTTOM = addr("_room_world_extension"), addr("_room_world_bottom")
WORLD_W, WORLD_H = addr("_room_world_width"), addr("_room_world_height")
NOI = ROM.with_suffix(".noi").read_text()

FAILS: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        FAILS.append(what)


def symbol(name: str) -> int:
    for line in NOI.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[1] == name:
            return int(parts[2], 16)
    raise SystemExit(f"missing symbol {name}")


def floor_room(pb) -> None:
    """An open 20x17 room with a wall border."""
    for i in range(20 * 17):
        pb.memory[TILEMAP + i] = 1
    for x in range(20):
        pb.memory[TILEMAP + x] = 2
        pb.memory[TILEMAP + 16 * 20 + x] = 2
    for y in range(17):
        pb.memory[TILEMAP + y * 20] = 2
        pb.memory[TILEMAP + y * 20 + 19] = 2


def shots(pb, aux=None):
    out = []
    for i in range(32):
        e = ENTITIES + i * ENTITY_SIZE
        if pb.memory[e] == 1 and pb.memory[e + 1] & 1 and (
                aux is None or pb.memory[e + OFF_AUX] == aux):
            out.append(e)
    return out


def shot_spots(pb) -> dict:
    return {e: (pos(pb, e, OFF_X), pos(pb, e, OFF_Y)) for e in shots(pb)}


def fired(before: dict, now: dict) -> bool:
    """A shot that was not there before. The count alone misses a bolt fired
    on the frame an old one goes; a reused slot shows as a jump."""
    return any(e not in before
               or max(abs(x - before[e][0]), abs(y - before[e][1])) > 8
               for e, (x, y) in now.items())


def fx_tiles(pb) -> set:
    return {pb.memory[ENTITIES + i * ENTITY_SIZE + OFF_SPRITE] for i in range(32)
            if pb.memory[ENTITIES + i * ENTITY_SIZE] == 4
            and pb.memory[ENTITIES + i * ENTITY_SIZE + 1] & 1}


def arena(hero_xy, enemy, exy, hp=10, hero_hp=40):
    pb = boot(0)
    spawn_arena(pb)
    floor_room(pb)
    put16(pb, PLAYER + 9, hero_xy[0])
    put16(pb, PLAYER + 11, hero_xy[1])
    pb.memory[PLAYER + 1] = pb.memory[PLAYER + 2] = hero_hp
    e = poke_enemy(pb, enemy, exy[0], exy[1], hp=hp)
    return pb, e


def hold_hero(pb, hero_xy, iframes=0) -> None:
    put16(pb, PLAYER + 9, hero_xy[0])
    put16(pb, PLAYER + 11, hero_xy[1])
    pb.memory[PLAYER + 15] = iframes


# ---- Hex Walker wave ----

def wave_speed_and_lane() -> None:
    print("[wave] speed, art and the locked lane")
    # Hero due east of the walker; the tell starts next frame.
    pb, e = arena((96, 63), ENEMY_HEX_WALKER, (40, 72))
    try:
        pb.memory[e + OFF_AI1] = HEX_WALK - 1
        seen, lane, trail = [], None, False
        # Room entry loads the caster art (#1304) unless a Basilisk owns it.
        art = int(pb.memory[symbol("_bas_art_have")] == 0)   # cfx_loaded
        head_tile = CFX_WAVE_HEAD if art else SPR_FX_BEAM_HEAD
        tail_tile = CFX_WAVE_TRAIL if art else SPR_FX_BEAM_TAIL
        for f in range(60):
            # Once the lane locks the hero jumps north-east, past the 2:1
            # boundary: a shot re-aimed at fire time would go NE (lane 1),
            # so only a locked lane still goes east (2).
            hold_hero(pb, (96, 63) if f < 2 else (60, 20), iframes=120)
            pb.tick()
            if lane is None and pb.memory[e + OFF_AI2] & 3 == 1:
                lane = (pb.memory[e + OFF_AI2] >> 2) & 7
            w = shots(pb, PROJ_AUX_HEX_WAVE)
            if w:
                s = w[0]
                seen.append((pos(pb, s, OFF_X), pos(pb, s, OFF_Y),
                             pb.memory[s + OFF_SPRITE]))
                trail |= tail_tile in fx_tiles(pb)
        check(lane == 2, f"the lane locked at the tell's start is east (2), got {lane}")
        steps = {(b[0] - a[0], b[1] - a[1]) for a, b in zip(seen, seen[1:])}
        check(steps == {(5, 0)}, f"the wave moves (5, 0) a frame, got {steps}")
        check(bool(seen) and seen[0][2] == head_tile,
              f"the wave draws the head tile {head_tile} (art {art})")
        check(trail, "a trail segment follows the head")
    finally:
        pb.stop(save=False)


def wave_dodge(distance: int, dodge: bool) -> bool:
    """Hit or not: the hero east of the walker at `distance`, on its lane."""
    ex, ey = 40, 72
    hero = (ex + distance - 5, ey - 9)       # hero box centre on the lane
    pb, e = arena(hero, ENEMY_HEX_WALKER, (ex, ey))
    try:
        pb.memory[PLAYER + 7] = 4             # SPD 4
        pb.memory[e + OFF_AI1] = HEX_WALK - 1
        hp0 = pb.memory[PLAYER + 2]
        if dodge:
            pb.button_press("down")
        for _ in range(16 + 40):
            pb.memory[PLAYER + 15] = 0
            if not dodge:
                put16(pb, PLAYER + 9, hero[0])
                put16(pb, PLAYER + 11, hero[1])
            pb.tick()
            if pb.memory[PLAYER + 2] < hp0:
                return True
        return False
    finally:
        pb.stop(save=False)


def wave_sidestep() -> None:
    print("[wave] an SPD-4 sidestep from the tell's start")
    for d in (24, 48, 80):
        check(wave_dodge(d, False), f"CONTROL: standing on the lane at {d} px is hit")
        check(not wave_dodge(d, True), f"stepping off the lane at {d} px is safe")


# ---- the ring ----

class PopCount:
    def __init__(self, pb):
        self.n = 0
        a = symbol("_sfx_play_ring_pop")
        pb.hook_register(a >> 16, a & 0xFFFF, self.hit, None)

    def hit(self, _ctx):
        self.n += 1


def ring_run(enemy, hero_off, strike, frames=80):
    """Hero at hero_off (centre offsets) from the caster; returns (damage
    taken, pops). With strike, the caster loses 1 HP on frame 2."""
    ex, ey = 80, 64
    hero = (ex + hero_off[0] - 5, ey + hero_off[1] - 9)
    pb, e = arena(hero, enemy, (ex, ey), hp=10)
    try:
        pops = PopCount(pb)
        if enemy == ENEMY_VEIL_MAGUS:
            pb.memory[e + OFF_AI1] = 0       # a fresh tell: visible throughout
        hp0 = pb.memory[PLAYER + 2]
        for f in range(frames):
            hold_hero(pb, hero, iframes=0 if f > 2 else 2)
            if enemy == ENEMY_HEX_WALKER:
                pb.memory[e + OFF_AI1] = 0   # keep walking: no wave
            else:
                pb.memory[e + OFF_AI1] = min(pb.memory[e + OFF_AI1], 10)
            if strike and f == 2:
                pb.memory[e + OFF_HP] -= 1
            pb.tick()
            pb.memory[PLAYER + 15] = pb.memory[PLAYER + 15] and 60
        return hp0 - pb.memory[PLAYER + 2], pops.n
    finally:
        pb.stop(save=False)


def ring_cases() -> None:
    for enemy, name, dmg in ((ENEMY_HEX_WALKER, "Hex Walker", 2),
                             (ENEMY_VEIL_MAGUS, "Veil Magus", 1)):
        print(f"[ring] {name}")
        took, pops = ring_run(enemy, (16, 0), False)
        check(took == dmg and pops == 1,
              f"a hero 16 px away: hit once for {dmg}, one pop (took {took}, pops {pops})")
        took, pops = ring_run(enemy, (26, 0), True)
        check(took == dmg and pops == 1,
              f"struck, hero 26 px away (inside 28): hit (took {took}, pops {pops})")
        took, pops = ring_run(enemy, (31, 0), True)
        check(took == 0 and pops == 1,
              f"struck, hero 31 px away (outside 28): ring, no hit (took {took}, pops {pops})")
        took, pops = ring_run(enemy, (40, 0), True)
        check(took == 0 and pops == 0,
              f"struck, hero 40 px away: no ring (took {took}, pops {pops})")
        took, pops = ring_run(enemy, (0, 40), False)
        check(took == 0 and pops == 0, f"hero 40 px away: no ring (pops {pops})")


def ring_cooldown() -> None:
    print("[ring] cooldown")
    ex, ey = 80, 64
    hero = (ex + 16 - 5, ey - 9)
    pb, e = arena(hero, ENEMY_HEX_WALKER, (ex, ey))
    try:
        pops = PopCount(pb)
        pop_frames, last = [], 0
        for f in range(400):
            hold_hero(pb, hero, iframes=0)
            pb.memory[e + OFF_AI1] = 0
            put16(pb, e + OFF_X, ex)          # the walk would carry it away
            put16(pb, e + OFF_Y, ey)
            pb.memory[PLAYER + 2] = 40
            pb.tick()
            if pops.n != last:
                pop_frames.append(f)
                last = pops.n
        gaps = [b - a for a, b in zip(pop_frames, pop_frames[1:])]
        # Pop to pop is the cooldown plus the next arm, tell and growth
        # (1 + 14 + 14 frames): a shorter cooldown shows up here.
        cycle = RING_COOLDOWN + 29
        check(len(pop_frames) >= 2 and all(abs(g - cycle) <= 1 for g in gaps),
              f"rings at {pop_frames}: {cycle} frames apart (cooldown {RING_COOLDOWN})")
    finally:
        pb.stop(save=False)


# ---- Veil Magus blink ----

def veil_blink() -> None:
    print("[veil] in-view teleports, rare off-screen, random linger")
    pb = boot(0)
    spawn_arena(pb)
    # A real wide room: floor in the core map and in both extension maps
    # (31x31 tiles in all), so off-view spots are walkable, as in a court.
    for i in range(20 * 17):
        pb.memory[TILEMAP + i] = 1
    for i in range(17 * 11):
        pb.memory[WIDE_EXT + i] = 1
    for i in range(14 * 31):
        pb.memory[WIDE_BOTTOM + i] = 1
    e = poke_enemy(pb, ENEMY_VEIL_MAGUS, 40, 40, hp=12)
    # The camera alternates between two sectors, so the game's sector
    # refresh runs and re-judges an off-view Magus's flag.
    cams = ((24, 16), (40, 32))
    lands, cycles = [], []          # cycles: (hold length, in view, shot, ring)
    phase_was, hold_start, shot, ring, inview_at_bolt = 0, None, False, False, False
    try:
        for f in range(120 * 60):     # ~90 teleports: P(no off-screen) ~ 0.02%
            cam = cams[(f // 150) & 1]
            pb.memory[WORLD_W], pb.memory[WORLD_H] = 224, 200
            pb.memory[CAM_X], pb.memory[CAM_Y] = cam
            # The hero at the bottom of the view: more than 20 px (its
            # larger axis) from every in-view spot, so no ring there.
            hold_hero(pb, (cam[0] + 8, cam[1] + 120), iframes=120)
            before = shot_spots(pb)
            pb.tick()
            phase = pb.memory[e + OFF_AI2] & 3
            ring |= pb.memory[e + OFF_RING] != 0
            if phase_was == 2 and phase == 0:
                x, y = pos(pb, e, OFF_X), pos(pb, e, OFF_Y)
                lands.append((x, y, bool(pb.memory[e + OFF_AI2] & 0x20), cam))
            if phase == 1 and phase_was != 1:
                hold_start = f
                inview_at_bolt = bool(pb.memory[e + 1] & 0x04)
                shot = fired(before, shot_spots(pb))
                ring = False
            if phase == 2 and phase_was == 1 and hold_start is not None:
                cycles.append((f - hold_start, inview_at_bolt, shot, ring))
            phase_was = phase
    finally:
        pb.stop(save=False)

    def in_view(x, y, cam):
        return (cam[0] <= x and x + 16 <= cam[0] + 160
                and cam[1] <= y and y + 16 <= cam[1] + 136)

    def overlaps(x, y, cam):
        return (cam[0] < x + 16 and x < cam[0] + 160
                and cam[1] < y + 16 and y < cam[1] + 136)

    inview = [(x, y, c) for x, y, o, c in lands if not o]
    off = [i for i, l in enumerate(lands) if l[2]]
    bad = [(x, y) for x, y, c in inview if not in_view(x, y, c)]
    print(f"  {len(lands)} teleports, {len(off)} off-screen, "
          f"holds {sorted({h for h, *_ in cycles})}")
    check(len(lands) >= 80, f"enough teleports to judge ({len(lands)})")
    check(not bad, f"every ordinary teleport lands in the camera view ({bad[:3]})")
    check(0 < len(off) <= len(lands) // 5, f"off-screen is rare: {len(off)} of {len(lands)}")
    check(all(b - a > 1 for a, b in zip(off, off[1:])), "never two off-screen in a row")
    check(all(i + 1 < len(lands) and not lands[i + 1][2] for i in off[:-1]),
          "the teleport after an off-screen one comes back into view")
    out = [(lands[i][0], lands[i][1]) for i in off
           if overlaps(lands[i][0], lands[i][1], lands[i][3])]
    check(not out, f"every off-screen teleport is out of view ({out[:3]})")
    seen = [c for c in cycles if c[1]]
    hidden = [c for c in cycles if not c[1]]
    check(all(c[2] for c in seen), "every in-view cycle fires its bolt")
    check(bool(hidden) and not any(c[2] for c in hidden),
          f"an out-of-view cycle never fires ({len(hidden)} of them)")
    # entity.c keeps an off-view Magus ticking (bit 5): without it the hold
    # would wait for the next camera sector change.
    check(all(c[0] == 16 for c in hidden),
          f"an out-of-view hold is 16 frames, it does not freeze ({[c[0] for c in hidden]})")
    # The linger cadence counts in-view cycles only; a ring during a hold
    # stretches it, so those cycles are left out of the length check.
    plain = [c for c in seen if not c[3]]
    idx = [i for i, c in enumerate(seen) if c[0] > 40 and not c[3]]
    runs = [b - a for a, b in zip(idx, idx[1:])]
    check(bool(idx) and all(abs(seen[i][0] - 76) <= 2 for i in idx),
          f"a linger holds ~76 frames ({[seen[i][0] for i in idx][:4]})")
    check(bool(runs) and min(runs) >= 2 and max(runs) <= 4,
          f"a linger every 2-4 in-view cycles ({runs})")
    check(all(c[0] in (16, 76) for c in plain),
          f"a hold is 16 or a 76-frame linger ({sorted({c[0] for c in plain})})")


def main() -> int:
    wave_speed_and_lane()
    wave_sidestep()
    ring_cases()
    ring_cooldown()
    veil_blink()
    if FAILS:
        print(f"[wizrobe-casters] FAIL {len(FAILS)}")
        return 1
    print("[wizrobe-casters] PASS wave, locked lane, sidestep, ring reach/cooldown/pop, "
          "in-view blink with rare off-screen and random linger")
    return 0


if __name__ == "__main__":
    sys.exit(main())
