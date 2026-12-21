#!/usr/bin/env python3
"""Read back the walking atlas and colours after real milestone pickups."""
from gen_gear_art import ART
from quintra_vram import vram
from test_hero_gear_word import (BOSSES, POWER_STONE_IDX, TIER, obj_palette,
                                 pack_round_trip, pickup, prep)
from test_solmar_views import start_run
from test_will_max import boot, clear_arena


def atlas(pb, slot):
    poses = []
    for rank in range(3):
        for band in (0, 82, 160):
            tile = band + ((slot + rank) % 5) * 4
            start = 0x8000 + tile * 16
            poses.append(bytes(vram(pb, 0, start, start + 64)))
    return poses


def check(hero):
    slot = hero if hero < 5 else 2
    pb = boot(slot) if hero < 5 else start_run(slot)
    try:
        clear_arena(pb)
        looks = []
        for tier, count in enumerate((0, 1, 3, 6)):
            if tier:
                pb.memory[BOSSES] = count
                pickup(pb, POWER_STONE_IDX)
            assert pb.memory[TIER] == tier, (hero, tier)
            poses, pal = atlas(pb, slot), obj_palette(pb, 1)
            assert pal not in [p for _, p in looks]
            if tier == 1:
                assert poses == looks[0][0]
            if tier >= 2:
                for i, (base, prev, now) in enumerate(zip(looks[0][0], looks[-1][0], poses)):
                    assert now[:32] != prev[:32], (hero, tier, i, "missing detail")
                    assert now[32:] == base[32:], (hero, tier, i, "footwork")
                assert pack_round_trip(pb, lambda p: atlas(p, slot)[0]) == poses[0]
                assert atlas(pb, slot) == poses, (hero, tier, "room resume")
            looks.append((poses, pal))
        # Lose the relics and re-enter the room. No stale crowns or fins.
        pb.memory[BOSSES] = 0
        prep(pb, inv=[])
        pack_round_trip(pb)
        assert pb.memory[TIER] == 0
        assert atlas(pb, slot) == looks[0][0], (hero, "base restore")
        return looks
    finally:
        pb.stop(save=False)


if __name__ == "__main__":
    for index, name in enumerate(ART):
        check(index)
        print("PASS", name)
