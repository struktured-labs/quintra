#!/usr/bin/env python3
"""Live-OAM regressions from the 2026-12-07 sprite audit.

1. Facet Ram (#500): its four OAM tiles always come from one authored pose
   block, 242..245 (E/W) or 246..249 (N/S). SDCC compiled `t3 = t + 3` in
   enemy_patrol.c as t + 5, which drew tile 247 into the E view and the
   Dread Reaper's 251 into the S view.
2. Sauran and Corvin (#504): the two profile-drawn heroes are X-flipped,
   with the columns swapped, while facing west, and drawn normally after
   facing east again. Sauran was left out of the first fix and walked
   backwards to the west.
"""
from quintra_new_monsters import boot, spawn_arena, poke_enemy
from test_will_max import clear_arena, put16, PLAYER

FACET_RAM = 33
PROFILE_HEROES = ((1, "sauran"), (2, "corvin"))
H_BLOCK, V_BLOCK = set(range(242, 246)), set(range(246, 250))


def facet_tiles(pb):
    return {pb.memory[0xFE00 + k * 4 + 2] for k in range(40)
            if 240 <= pb.memory[0xFE00 + k * 4 + 2] <= 255}


def check_facet_ram():
    pb = boot(0)
    spawn_arena(pb)
    seen = set()
    for st in (0, 2, 4, 6):
        e = poke_enemy(pb, FACET_RAM, 60, 60, hp=30)
        pb.memory[e + 12] = 242      # SPR_MEDIUM_FACET_RAM_H
        pb.memory[e + 13] = 6
        pb.memory[e + 15] = st       # facing (state & 6)
        pb.memory[e + 25] = 0xDD
        for _ in range(40):          # the patrol turns on its own too
            put16(pb, PLAYER + 9, 140)
            put16(pb, PLAYER + 11, 120)
            pb.memory[PLAYER + 15] = 120
            pb.tick()
            t = facet_tiles(pb)
            if len(t) == 4:
                assert t == H_BLOCK or t == V_BLOCK, f"facing {st}: mixed tiles {sorted(t)}"
                seen.add(frozenset(t))
    # A poked patrol turns to E/W before it draws, so only the H view is
    # reliably reached here; it is the view the old t + 5 broke (tile 247).
    assert seen, "Facet Ram never drew"
    pb.stop(save=False)
    print(f"facet ram: every frame draws one pose block ({len(seen)} view(s) seen)")


def hero_oam(pb):
    return ([pb.memory[0xFE00 + k * 4 + 2] for k in range(4)],
            [pb.memory[0xFE00 + k * 4 + 3] & 0x20 for k in range(4)])


def check_profile_flip(cls, name):
    pb = boot(cls)
    clear_arena(pb)
    put16(pb, PLAYER + 9, 100)
    put16(pb, PLAYER + 11, 72)
    pb.tick(30)
    # A fresh room faces down (the profile heroes' down view); face east.
    pb.button_press("right")
    pb.tick(10)
    pb.button_release("right")
    pb.tick(20)
    east_tiles, east_flip = hero_oam(pb)
    assert not any(east_flip), f"{name} starts mirrored"
    pb.button_press("left")
    pb.tick(20)
    pb.button_release("left")
    pb.tick(20)
    tiles, flip = hero_oam(pb)
    assert all(flip), f"{name} facing west is not mirrored: {flip}"
    assert tiles == [east_tiles[1], east_tiles[0], east_tiles[3], east_tiles[2]], \
        f"{name}: west columns not swapped: {tiles} vs {east_tiles}"
    pb.button_press("right")
    pb.tick(10)
    pb.button_release("right")
    pb.tick(10)
    tiles, flip = hero_oam(pb)
    assert not any(flip) and tiles == east_tiles, f"{name} stays mirrored facing east"
    pb.stop(save=False)
    print(f"{name}: mirrored with swapped columns facing west, normal facing east")


if __name__ == "__main__":
    check_facet_ram()
    for cls, name in PROFILE_HEROES:
        check_profile_flip(cls, name)
    print("PASS test_sprite_audit_fixes")
