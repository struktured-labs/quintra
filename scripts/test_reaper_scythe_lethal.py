#!/usr/bin/env python3
"""The Stage Reaper's mortal scythe can finish a hero at one heart (#1089).

The scythe took the hero to one heart (2 half-hearts) and never lower, so a
hero at one heart or less shrugged it off forever. Now:

* above one heart it still leaves exactly one heart (no one-shot from full);
* on Normal one hit takes at most half the hero's max HP (#1144): from full
  the hero keeps half, so the 15-to-2 collapse needs two scythes;
* at one heart or less it is a killing blow: the normal death beat starts;
* that killing blow goes through the usual revive path, so a Phoenix Thread
  answers it (the thread is spent, the hero stands at half HP);
* on Easy the scythe still never kills: one heart stays one heart;
* on Easy one hit takes no more than on Normal (#1988): the same half-max cap,
  so from full an Easy hero keeps half too, not one heart.

Each case releases a real mortal cast from the return-leg Reaper and steers
the hero into the scythe itself; the other lanes are retired and the Reaper is
parked in a far corner, so only the scythe can land.
"""
from test_reaper_respec import SEED, find_scythe, hostile_shots
from test_return_miniboss import TARGET, TIMER, return_cell
from test_stage_archetypes import EN, PL, RS, TM, addr, generated_room, put16

PHOENIX_THREAD = 33
INVENTORY = PL + 24
HP_MAX = 12


def get16(pb, where):
    v = pb.memory[where] | (pb.memory[where + 1] << 8)
    return v - 0x10000 if v & 0x8000 else v


def release_scythe(pb, target):
    put16(pb, TIMER, 200)                   # escort stays home
    pb.memory[target + 22] = 0              # title-card truce over
    pb.memory[target + 19] = 1              # mortal cast
    pb.memory[target + 20] = 1              # releases next tick
    pb.memory[target + 21] = 2
    before = hostile_shots(pb)
    for _ in range(4):
        pb.memory[target + 18] = 0
        put16(pb, target + 3, 80)
        put16(pb, target + 7, 64)
        pb.memory[PL + 15] = 120            # nothing lands while it casts
        pb.tick()
        scythe = find_scythe(pb)
        if scythe:
            break
    assert scythe, 'Reaper never released the scythe'
    pb.memory[PL + 15] = 120
    pb.tick()
    # Only the scythe may touch the hero: retire the ordinary lanes.
    for e in hostile_shots(pb) - before:
        if e != scythe:
            pb.memory[e + 1] = 0
    return scythe


def take_scythe(pb, target, hp, phoenix=False):
    """Set hp, steer the hero into a fresh scythe; return (hp, death, slot)."""
    scythe = release_scythe(pb, target)
    pb.memory[PL + 1] = HP_MAX
    pb.memory[PL + 2] = hp
    pb.memory[INVENTORY] = PHOENIX_THREAD if phoenix else 0xFF
    death = addr('_death_timer')
    for _ in range(30):
        if not find_scythe(pb):
            break
        put16(pb, PL + 9, get16(pb, scythe + 3) - 4)
        put16(pb, PL + 11, get16(pb, scythe + 7) - 4)
        pb.memory[PL + 15] = 0
        pb.memory[PL + 20] = 0              # no Sauran guard
        # Park the Reaper in the far corner: only the scythe may touch the
        # hero, never its caster's body.
        pb.memory[target + 18] = 0
        put16(pb, target + 3, 136)
        put16(pb, target + 7, 104)
        pb.tick()
    assert not find_scythe(pb), 'the scythe never reached the hero'
    return pb.memory[PL + 2], pb.memory[death], pb.memory[INVENTORY]


def run(case, easy=0):
    out = {}
    stage = 0
    cell = return_cell(stage)

    def prepare(pb, _):
        pb.memory[RS + 26] = easy               # 0 Normal, 1 Easy
        pb.memory[RS + 23] |= 1 << stage
        pb.memory[RS + 53] |= 1 << cell

    def inspect(pb, _):
        target = EN + pb.memory[TARGET] * 28
        assert pb.memory[target + 17] == 34, 'hunt target is not the Reaper'
        for y in range(3, 13):
            for x in range(3, 17):
                pb.memory[TM + y * 20 + x] = 1
        for i in range(32):
            e = EN + i * 28
            if e != target and pb.memory[e + 1] & 1:
                pb.memory[e + 1] = 0
        out['result'] = take_scythe(pb, target, *case)

    generated_room(stage, SEED, local_room=cell, pre_cross=prepare, probe=inspect)
    return out['result']


def main():
    hp, death, _ = run((HP_MAX,))
    print(f'[scythe-lethal] full hp {HP_MAX} -> hp {hp}, death_timer {death}')
    assert (hp, death) == (HP_MAX - (HP_MAX >> 1), 0), \
        'from full HP one Normal scythe must take at most half the max HP'
    hp, death, _ = run((HP_MAX - 2,))
    print(f'[scythe-lethal] hp {HP_MAX - 2} -> hp {hp}, death_timer {death}')
    assert (hp, death) == (HP_MAX - 2 - (HP_MAX >> 1), 0), \
        'a Normal scythe took more than half the max HP'

    hp, death, _ = run((6,))
    print(f'[scythe-lethal] 3 hearts -> hp {hp}, death_timer {death}')
    assert (hp, death) == (2, 0), 'from 3 hearts the scythe must leave one heart'

    for start in (2, 1):
        hp, death, _ = run((start,))
        print(f'[scythe-lethal] hp {start} -> hp {hp}, death_timer {death}')
        assert hp == 0 and death, f'the scythe spared a hero at hp {start}'

    hp, death, slot = run((2, True))
    print(f'[scythe-lethal] hp 2 + Phoenix Thread -> hp {hp}, death_timer {death}, '
          f'slot {slot:#04x}')
    assert hp == (HP_MAX + 1) >> 1 and not death and slot == 0xFF, \
        'the killing scythe did not go through the Phoenix Thread revive'
    # #1988: Easy takes Normal's hit above one heart and spares at or below it.
    want = {HP_MAX: HP_MAX >> 1, HP_MAX - 2: HP_MAX - 2 - (HP_MAX >> 1), 6: 2, 3: 2, 2: 2, 1: 1}
    normal = {HP_MAX: HP_MAX >> 1, HP_MAX - 2: HP_MAX - 2 - (HP_MAX >> 1), 6: 2, 2: 0, 1: 0}
    for start in (HP_MAX, HP_MAX - 2, 6, 3, 2, 1):
        hp, death, _ = run((start,), easy=1)
        print(f'[scythe-lethal] Easy hp {start} -> hp {hp}, death_timer {death}')
        assert (hp, death) == (want[start], 0), f'Easy hp {start}: want {want[start]}'
        if start in normal:
            assert hp >= normal[start], f'Easy lost more than Normal from hp {start}'
    hp, death, _ = run((3,))
    print(f'[scythe-lethal] hp 3 -> hp {hp}, death_timer {death}')
    assert (hp, death) == (2, 0), 'from hp 3 the Normal scythe must leave one heart'
    print('[scythe-lethal] PASS one heart from above, lethal at one heart or '
          'less on Normal, at most half max HP a hit on both, never lethal on '
          'Easy, Phoenix Thread answers it')


if __name__ == '__main__':
    main()
