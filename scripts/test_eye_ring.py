#!/usr/bin/env python3
"""The Watcher ring (#2099): the stage-2 trap hunt's circle fires, catches a
hero parked at a diagonal, is dodged by stepping off its line, and from full
HP its first strike leaves the hero alive (the Reaper scythe's rule).

Runs the hunt body in a real return court (the test_return_miniboss fixture)
with every other hostile and shot cleared each frame, so the only damage is
the ring's."""
from test_return_miniboss import SEED, return_cell
from test_stage_archetypes import EN, PL, RS, TM, addr, generated_room, put16

TARGET = addr('_room_encounter_target')
GUARD = addr('_room_return_guard_ticks')
RING_T = addr('_eye_ring_t')
RING_R = addr('_eye_ring_r')
RING_HITS = addr('_eye_ring_hits')
RING_X, RING_Y = addr('_eye_ring_x'), addr('_eye_ring_y')
BAND = 7                      # eye_ring.c RING_BAND
BOSS_X, BOSS_Y = 80, 64       # the body's top-left; its middle is +8
PARK = (40, 24)               # a diagonal firing spot, up and left


def s16(pb, a):
    v = pb.memory[a] | pb.memory[a + 1] << 8
    return v - 0x10000 if v & 0x8000 else v


def hold(pb, hero, refill):
    """One frame: only the hunt body lives, the hero stays put."""
    target = EN + pb.memory[TARGET] * 28
    for i in range(32):
        e = EN + i * 28
        if e != target and pb.memory[e] in (1, 2):
            pb.memory[e] = pb.memory[e + 1] = 0
    put16(pb, PL + 9, hero[0])
    put16(pb, PL + 11, hero[1])
    pb.memory[PL + 20] = 0                     # no Sauran guard
    if refill:
        pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.memory[PL + 15] = 0
    pb.memory[target + 14] = 150               # it never dies in the test
    pb.tick()


def arena(pb):
    target = EN + pb.memory[TARGET] * 28
    assert pb.memory[target + 17] == 34, 'no hunt body'
    for y in range(2, 14):
        for x in range(2, 18):
            pb.memory[TM + y * 20 + x] = 1
    put16(pb, target + 3, BOSS_X)
    put16(pb, target + 7, BOSS_Y)
    pb.memory[target + 22] = 0                 # name-card truce over
    pb.memory[GUARD] = 0
    return target


def parked(stage, easy=False):
    """10 s at a diagonal: the ring must come and catch the hero."""
    cell = return_cell(stage)
    seen = {}

    def prepare(pb, _):
        pb.memory[RS + 26] = easy
        pb.memory[RS + 23] |= 1 << stage
        pb.memory[RS + 53] |= 1 << cell

    def inspect(pb, _):
        arena(pb)
        pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.memory[PL + 15] = 0
        casts, first = 0, None
        up = 0
        for f in range(600):
            before = pb.memory[PL + 2]
            hits = pb.memory[RING_HITS]
            hold(pb, PARK, refill=first is not None)
            if pb.memory[RING_T] and not up:
                casts += 1
            up = pb.memory[RING_T]
            if pb.memory[RING_HITS] > hits and first is None:
                first = (before, pb.memory[PL + 2], pb.memory[PL + 1])
        seen.update(casts=casts, hits=pb.memory[RING_HITS], first=first)

    generated_room(stage, SEED, local_room=cell, pre_cross=prepare, probe=inspect,
                   difficulty="easy" if easy else "normal")
    return seen


def dodge(stage, outward):
    """Step off the line once the circle is drawn: no strike lands."""
    cell = return_cell(stage)
    seen = {}

    def prepare(pb, _):
        pb.memory[RS + 23] |= 1 << stage
        pb.memory[RS + 53] |= 1 << cell

    def inspect(pb, _):
        arena(pb)
        hero = PARK
        drawn = struck = 0
        for f in range(600):
            hits = pb.memory[RING_HITS]
            hold(pb, hero, refill=True)
            if pb.memory[RING_T] and not drawn:
                drawn = 1
                cx, cy = s16(pb, RING_X), s16(pb, RING_Y)
                r = pb.memory[RING_R]
                hx, hy = hero[0] + 8 - cx, hero[1] + 8 - cy
                d = max(abs(hx), abs(hy)) + (min(abs(hx), abs(hy)) * 3 >> 3)
                # Along the line to the middle, BAND + 6 px off the circle.
                want = r + (BAND + 6 if outward else -(BAND + 6))
                hero = (cx - 8 + hx * want // d, cy - 8 + hy * want // d)
            if drawn and not pb.memory[RING_T]:
                struck = 1
                seen['hit'] = pb.memory[RING_HITS] > hits
                break
        seen.update(drawn=drawn, struck=struck)

    generated_room(stage, SEED, local_room=cell, pre_cross=prepare, probe=inspect)
    return seen


if __name__ == '__main__':
    reaper = parked(0)
    assert reaper['casts'] == 0, ('the stage-1 Reaper drew a ring', reaper)
    eye = parked(1)
    assert eye['casts'] >= 2, ('the ring did not come', eye)
    assert eye['hits'] >= 1, ('a hero parked at a diagonal for 10 s was never hit', eye)
    hp_before, hp_after, hp_max = eye['first']
    assert hp_before == hp_max and 0 < hp_after <= hp_max - hp_max // 2, (
        'first strike from full is not the scythe rule', eye['first'])
    easy = parked(1, easy=True)
    assert easy['hits'] >= 1 and easy['first'][1] > 0, ('Easy', easy)
    for outward in (True, False):
        d = dodge(1, outward)
        assert d.get('drawn') and d.get('struck'), ('no ring to dodge', d)
        assert not d['hit'], ('stepping ' + ('out' if outward else 'in')
                              + ' off the line still took the strike', d)
    print(f"[eye-ring] PASS stage 2: {eye['casts']} rings in 10 s, parked hero hit "
          f"{eye['hits']}x, first strike {hp_before}->{hp_after} of {hp_max}; "
          f"Easy {easy['first'][0]}->{easy['first'][1]}; dodged stepping out and in; "
          f"stage 1 Reaper draws none")
