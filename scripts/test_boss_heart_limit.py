#!/usr/bin/env python3
"""#2011: no third heart from any live arena, no cap on victory rewards."""
from test_boss_identity import EN, PL, addr, enter_boss
from test_cinder_phase_heal import heart_pickups
from test_enemy_shot_shapes import Caller
from test_hexa_dragmar import qualified_sanctum


def probe(stage):
    if stage == 9:
        pb = qualified_sanctum()
        core = EN + pb.memory[addr("_hexa_core_entity")] * 28
    else:
        pb, core = enter_boss(stage, keep_open=True)
    try:
        m = pb.memory
        call = Caller(pb).call
        budget = addr("_boss_hearts_left")
        spawn = addr("_pickup_spawn")
        assert m[budget] == 2, (stage, m[budget])
        for remaining in (1, 0):
            slot = call(spawn, (0, 1), (64, 2), (96, 2))
            assert slot < 32 and m[budget] == remaining, (stage, slot, m[budget])
            # Free the slot. A limit on simultaneous pickups would allow
            # another drop after each collection.
            m[EN + slot * 28] = m[EN + slot * 28 + 1] = 0
        assert call(spawn, (0, 1), (64, 2), (96, 2)) == 255
        assert call(spawn, (1, 1), (64, 2), (96, 2)) < 32, "coin capped"
        assert not heart_pickups(pb)
        m[PL + 2] = m[PL + 1]
        slot = (core - EN) // 28
        m[core + 14] = 1
        call(addr("_combat_defeat_enemy"), (slot, 1), ((slot + 1) % 32, 1), (0, 1))
        assert m[budget] == 255, "victory did not lift the limit"
        assert len(heart_pickups(pb)) >= 2, (stage, "missing victory hearts")
        # And they stay. The Kiln King's first spoil heart took his freed
        # slot, cinder_draw still read it as the boss, and it was gone
        # within about ten frames.
        for _ in range(30):
            m[PL + 2] = m[PL + 1]
            pb.tick()
        assert len(heart_pickups(pb)) >= 2, (stage, "a victory heart vanished")
    finally:
        pb.stop(save=False)


if __name__ == "__main__":
    for stage in range(10):
        probe(stage)
    print("[boss-heart-limit] PASS ten arenas and their spoils")
