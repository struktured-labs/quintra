#!/usr/bin/env python3
"""The Kiln King must make it obvious when a hit hurts it (issue #248, #1480).

Carmelo, on hardware, could not tell whether he was hurting the stage 3
boss. Its one weak point is the firebox door, and only while it is open.
This locks the feedback for both outcomes:

  * Open-door hit: HP drops, the impact plays (#1738), no armour clink, and the
    kiln's brick flashes white (BG palette 5, colour 1) for a beat.
  * Brick hit, or a hit on the shut door: HP holds, the armour clink plays
    instead of a hit sound, a spark is counted, and the brick never flashes.
  * The open door glows (palette 6 burns brighter than the brick's 5).
  * The boss HP bar (the top-right overlay since #522) shows during the
    kiln's acts.
"""
from test_boss_identity import addr, enter_boss
from test_kiln_king import (
    DOOR, KM_BACKDRAFT, KM_CRACKED, box, force, fuse, run, shot_at,
)
from test_will_sfx import sfx_ids

SFX = sfx_ids()
SFX_PLAY = addr("_sfx_play")
CLINKS = addr("_cinder_clink_count")
SPARKS = addr("_cinder_armor_sparks")
WHITE = 0x7FFF
IMPACT = "impact"


def bg_pal(pb, slot):
    out = []
    for i in range(4):
        pb.memory[0xFF68] = slot * 8 + i * 2
        lo = pb.memory[0xFF69]
        pb.memory[0xFF68] = slot * 8 + i * 2 + 1
        out.append(lo | (pb.memory[0xFF69] << 8))
    return out


def luma(c):
    return 0.299 * (c & 31) + 0.587 * ((c >> 5) & 31) + 0.114 * ((c >> 10) & 31)


def hook_sfx(pb):
    seen = []
    pb.hook_register(SFX_PLAY >> 16, SFX_PLAY & 0xFFFF,
                     lambda _ctx: seen.append(pb.register_file.A), None)
    a = addr("_sfx_play_boss_hit")       # #1738: every Colossus's hit
    pb.hook_register(a >> 16, a & 0xFFFF, lambda _ctx: seen.append(IMPACT), None)
    return seen


def shoot(pb, boss, seen, x, y, hero, frames=14):
    """One stationary shot at (x, y): what it did."""
    hp0, cl0, sp0 = pb.memory[boss + 14], pb.memory[CLINKS], pb.memory[SPARKS]
    seen.clear()
    e = shot_at(pb, x, y)
    white = 0
    for _ in range(frames):
        run(pb, boss, 1, hero)
        if bg_pal(pb, 5)[1] == WHITE:
            white += 1
    live = pb.memory[e] == 1 and (pb.memory[e + 1] & 0x11) == 0x11
    pb.memory[e] = pb.memory[e + 1] = 0
    return {"dhp": hp0 - pb.memory[boss + 14], "clinks": pb.memory[CLINKS] - cl0,
            "sparks": pb.memory[SPARKS] - sp0, "white": white, "live": bool(live),
            "hit_sfx": seen.count(SFX["SFX_HIT"]) + seen.count(IMPACT)}


def main():
    pb, boss = enter_boss(2, keep_open=True)
    hero = (16, 112)
    try:
        seen = hook_sfx(pb)
        fuse(pb, boss, hero)
        bx, by = box(pb)
        # Shut: hold it in a mode that leaves the door alone.
        force(pb, KM_CRACKED, 0)
        pb.memory[DOOR] = 0
        # The fuse's roar and voice hold the channels a while; the clink
        # only sounds (and counts) on free channels.
        run(pb, boss, 150, hero)
        for dx, dy in ((31, 31), (8, 30), (50, 20)):
            # Re-pin the hold (CRACKED ends after 90 ticks and the kiln
            # walks on) and aim at where the kiln stands now.
            force(pb, KM_CRACKED, 0)
            pb.memory[DOOR] = 0
            bx, by = box(pb)
            where = (bx + dx, by + dy)
            r = shoot(pb, boss, seen, *where, hero)
            print("  armour", where, r)
            assert r["dhp"] == 0 and not r["live"], r
            assert r["hit_sfx"] == 0, f"an armoured hit sounded like damage: {r}"
            assert r["clinks"] == 1, f"an armoured hit did not clink once: {r}"
            assert r["sparks"] >= 1, f"an armoured hit made no spark: {r}"
            assert r["white"] == 0, f"an armoured hit flashed like damage: {r}"
            run(pb, boss, 20, hero)          # the clink cools (8 ticks)
        shut_glow = luma(bg_pal(pb, 6)[1])

        # Open (a backdraft holds it open).
        force(pb, KM_BACKDRAFT, 0)
        bx, by = box(pb)
        run(pb, boss, 6, hero)
        assert pb.memory[DOOR], "the backdraft did not open the door"
        open_glow = luma(bg_pal(pb, 6)[1])
        assert open_glow > shut_glow + 4, f"the open door does not glow: {shut_glow} -> {open_glow}"
        r = shoot(pb, boss, seen, bx + 31, by + 31, hero)
        print("  open door", r)
        assert r["dhp"] > 0, f"an open-door hit did no damage: {r}"
        assert r["hit_sfx"] >= 1, f"a damaging hit played no impact: {r}"
        assert r["clinks"] == 0, f"a damaging hit also clinked: {r}"
        assert r["white"] >= 2, f"a damaging hit did not flash the kiln: {r}"

        # The boss HP bar is up during the kiln.
        bar_on = pb.memory[addr("_boss_bar_on")]
        assert bar_on, "the boss HP bar is not shown during the kiln"
        print(f"  door glow {shut_glow:.1f} -> {open_glow:.1f}; boss bar on")
    finally:
        pb.stop(save=False)
    print("PASS test_cinder_hit_feedback")


if __name__ == "__main__":
    main()
