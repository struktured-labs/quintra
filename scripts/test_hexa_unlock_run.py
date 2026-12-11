#!/usr/bin/env python3
"""Hexa Dragmar unlock follows "this run cleared a Stage Reaper" (#327).

The spec (2026-11-09-hexa-dragmar.md §0.2) offers Dragmar after the Void Lord
when this run has cleared the Stage Reaper and found the companion. The kill
used to live only in dungeon_puzzles, which every dungeon start wipes, so a
Reaper felled in stages 1-8 never counted.

  1. Kill a real return-leg Reaper hunt (stage 1 dungeon): both the
     per-dungeon bit and the run-long bit (powerup_shrines bit 7) are set.
  2. Wipe dungeon_puzzles exactly as the next dungeon start does.
  3. A qualified Void Lord results page (companion found) now offers
     DRAGMAR, and A enters the Hexa sanctum.
"""
from test_hexa_dragmar import (
    COMPANION_DISCOVERED, HEXA_ON, RUN_REAPER, enter_sanctum, offer_victory,
    skip_to_results,
)
from test_return_miniboss import SEED, TARGET, return_cell, shoot_burst, tick
from test_stage_archetypes import EN, PL, RS, TM, generated_room, put16

DUNGEON_PUZZLES = RS + 27
COMPANION = RS + 51
POWERUP_SHRINES = RS + 69     # PRE_SHRINE_RS_SIZE: the field after it
RUN_REAPER_RUN = 0x80


def kill_hunt(pb):
    target = EN + pb.memory[TARGET] * 28
    assert pb.memory[target + 17] == 34, 'hunt target is not the Dread Reaper'
    for y in range(3, 13):
        for x in range(3, 17):
            pb.memory[TM + y * 20 + x] = 1
    for _ in range(60):
        if pb.memory[target] != 2:
            break
        for i in range(32):
            e = EN + i * 28
            if pb.memory[e] in (1, 4):
                pb.memory[e] = pb.memory[e + 1] = 0
        put16(pb, PL + 9, 40)
        put16(pb, PL + 11, 64)
        put16(pb, target + 3, 80)
        put16(pb, target + 7, 64)
        pb.memory[target + 22] = 90
        shoot_burst(pb)
        tick(pb, 20)
    assert pb.memory[target] != 2, 'the Reaper hunt could not be defeated'
    tick(pb, 20)


def main():
    cell = return_cell(0)
    seen = {}

    def prepare(pb, _):
        pb.memory[RS + 23] |= 1
        pb.memory[RS + 53] |= 1 << cell

    def probe(pb, _):
        assert not pb.memory[POWERUP_SHRINES] & RUN_REAPER_RUN
        kill_hunt(pb)
        seen['puzzles'] = pb.memory[DUNGEON_PUZZLES]
        seen['shrines'] = pb.memory[POWERUP_SHRINES]
        assert seen['puzzles'] & RUN_REAPER, ('kill missed the dungeon bit', seen)
        assert seen['shrines'] & RUN_REAPER_RUN, ('kill missed the run bit', seen)
        # The next dungeon start zeroes dungeon_puzzles; the run bit stays.
        pb.memory[DUNGEON_PUZZLES] = 0
        pb.memory[COMPANION] |= COMPANION_DISCOVERED
        offer_victory(pb)
        skip_to_results(pb)
        enter_sanctum(pb)
        assert pb.memory[HEXA_ON] == 1
        seen['sanctum'] = True

    generated_room(0, SEED, local_room=cell, pre_cross=prepare, probe=probe)
    assert seen.get('sanctum'), seen
    print(f"[hexa-unlock] PASS earlier-dungeon Reaper kill unlocks Dragmar {seen}")


if __name__ == '__main__':
    main()
