#!/usr/bin/env python3
"""The trap dasher's mortal dash (#2070): the stage-3 hunt body (variant 2)
aims its dash eight ways at the hero, marking the lane through a
Reaper-length tell; the lane follows the hero and locks 14 frames before the
dash. A hero standing in the lane, straight or diagonal,
takes the scythe's rule from the dash (from full HP: at most half max HP,
never lethal), and a hero who steps off the lane once it has locked takes
nothing.

Runs the hunt in a real return court (the test_return_miniboss fixture)
with every other hostile and shot cleared each frame."""
from test_return_miniboss import SEED, return_cell
from test_stage_archetypes import EN, PL, RS, TM, addr, generated_room, put16

TARGET = addr('_room_encounter_target')
GUARD = addr('_room_return_guard_ticks')
SCYTHE_TILE = 254             # SPR_FX_MORTAL_SCYTHE
BOSS_X, BOSS_Y = 72, 64
STAGE = 2                     # stage 3: bosses_beaten 2, the dasher


def s16(pb, a):
    v = pb.memory[a] | pb.memory[a + 1] << 8
    return v - 0x10000 if v & 0x8000 else v


def run(offset, easy=False, sidestep=0):
    cell = return_cell(STAGE)
    seen = {}

    def prepare(pb, _):
        pb.memory[RS + 26] = easy
        pb.memory[RS + 23] |= 1 << STAGE
        pb.memory[RS + 53] |= 1 << cell

    def inspect(pb, _):
        target = EN + pb.memory[TARGET] * 28
        assert pb.memory[target + 17] == 34, 'no hunt body'
        for y in range(2, 14):
            for x in range(2, 19):
                pb.memory[TM + y * 20 + x] = 1
        put16(pb, target + 3, BOSS_X)
        put16(pb, target + 7, BOSS_Y)
        pb.memory[target + 22] = 0          # name-card truce over
        pb.memory[target + 19] = 0          # stalk phase,
        pb.memory[target + 20] = 1          # its tell due next tick
        pb.memory[GUARD] = 0
        hero = (BOSS_X + offset[0], BOSS_Y + offset[1])
        stepped = False
        hp_max = pb.memory[PL + 1]
        pb.memory[PL + 2] = hp_max
        pb.memory[PL + 15] = 0
        phases, marks, tell = [], 0, 0
        for f in range(200):
            for i in range(32):
                e = EN + i * 28
                if e != target and pb.memory[e] in (1, 2):
                    pb.memory[e] = pb.memory[e + 1] = 0
                if (pb.memory[e] == 4 and pb.memory[e + 12] == SCYTHE_TILE
                        and pb.memory[target + 19] == 1
                        and s16(pb, e + 3) > BOSS_X + 8):
                    marks += 1
            if (sidestep and not stepped and pb.memory[target + 19] == 1
                    and pb.memory[target + 20] <= 14):
                # The lane has locked (DASH_LOCK): step off it, square to it.
                hero, stepped = (hero[0], hero[1] + sidestep), True
            put16(pb, PL + 9, hero[0])
            put16(pb, PL + 11, hero[1])
            pb.memory[PL + 20] = 0
            pb.memory[target + 14] = 150
            pb.tick()
            ph = pb.memory[target + 19]
            tell += ph == 1
            if not phases or phases[-1] != ph:
                phases.append(ph)
            if phases[-2:] == [2, 3]:
                break
        seen.update(phases=phases, marks=marks, tell=tell,
                    hp=pb.memory[PL + 2], hp_max=hp_max,
                    moved=max(abs(s16(pb, target + 3) - BOSS_X),
                              abs(s16(pb, target + 7) - BOSS_Y)))

    generated_room(STAGE, SEED, local_room=cell, pre_cross=prepare, probe=inspect,
                   difficulty="easy" if easy else "normal")
    return seen


if __name__ == '__main__':
    hit = run((44, 0))
    assert hit['phases'][:4] == [0, 1, 2, 3], ('no dash', hit)
    assert hit['tell'] >= 40, ('tell shorter than the Reaper scythe', hit)
    assert hit['marks'] >= 1, ('the committed lane was never marked', hit)
    assert hit['moved'] >= 24, ('the dash did not go at the hero', hit)
    assert hit['hp'] == hit['hp_max'] - hit['hp_max'] // 2, (
        'a hero in the lane did not take the scythe rule from full HP', hit)
    diag = run((34, 34))
    assert diag['moved'] >= 24 and diag['hp'] == diag['hp_max'] - diag['hp_max'] // 2, (
        'a hero at a diagonal was not in the aimed lane', diag)
    miss = run((44, 0), sidestep=-28)
    assert miss['phases'][:4] == [0, 1, 2, 3], ('no dash', miss)
    assert miss['hp'] == miss['hp_max'], ('a hero beside the lane was hit', miss)
    easy = run((44, 0), easy=True)
    assert 0 < easy['hp'] < easy['hp_max'], ('Easy', easy)
    print(f"[hunt-dash] PASS stage 3 dasher: tell {hit['tell']} frames, "
          f"{hit['marks']} lane marks, in-lane hero {hit['hp_max']}->{hit['hp']}, "
          f"diagonal hero hit, a sidestep on the lock untouched, Easy {easy['hp_max']}->{easy['hp']}")
