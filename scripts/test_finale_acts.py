#!/usr/bin/env python3
"""#318: Blood Hydra and Void Lord are four-act fights.

Live ROM. For each act the boss HP is set to the act's threshold
(full, 3/4, 1/2, 1/4). The test checks that the phase byte reaches
act + 1, that boss_act / boss_phase hold the right values, and that the
old lanes and arcs stay gone. Both bosses throw the bullet kit's curtains
(#1766): test_hydra_volley.py and test_unnamer_volley.py check those.
"""
from test_boss_identity import EN, PL, addr, enter_boss

ENT = 28
SHOT_ARC, SHOT_LANE = 0, 6
BOSS_ACT = addr("_boss_act")
BOSS_PHASE = addr("_boss_phase")


def shots(pb, seen):
    for slot in range(32):
        e = EN + slot * ENT
        if pb.memory[e] != 1 or not pb.memory[e + 1] & 1 or not pb.memory[e + 1] & 0x80:
            continue
        if pb.memory[e + 17 + 3] != 0:   # only fresh shots (age 0)
            continue
        seen.add((pb.memory[e + 17 + 1], pb.memory[e + 15]))


def run(stage, act):
    pb, boss = enter_boss(stage, keep_open=True)
    try:
        # boss_tick latches the max HP into ai_data[6] on its first update.
        for _ in range(300):
            if pb.memory[boss + 23]:
                break
            pb.tick()
        top = pb.memory[boss + 23]
        assert top, 'boss never latched its max HP'
        hp = [top, top - (top >> 2), top >> 1, top >> 2][act]
        seen = set()
        for frame in range(900):
            pb.memory[boss + 14] = max(1, hp)
            pb.memory[PL + 2] = pb.memory[PL + 1]
            pb.memory[PL + 15] = 60
            pb.tick()
            shots(pb, seen)
        phase_byte = pb.memory[boss + 2]
        result = dict(phase_byte=phase_byte, act=pb.memory[BOSS_ACT],
                      phase=pb.memory[BOSS_PHASE], shots=sorted(seen))
    finally:
        pb.stop(save=False)
    assert result['phase_byte'] == act + 1, (stage, act, result)
    assert result['act'] == act, (stage, act, result)
    assert result['phase'] == max(0, act - 1), (stage, act, result)
    return result


def main():
    for stage in (7, 8):
        for act in range(4):
            r = run(stage, act)
            s = set(r['shots'])
            lanes = {speed for pattern, speed in s if pattern == SHOT_LANE}
            arcs = {speed for pattern, speed in s if pattern == SHOT_ARC}
            # Falling Stars and Blood Rain are arcs of speed 0.
            assert not lanes and 1 not in arcs, ('the old volleys are back', stage, act, s)
            print(f'[finale-acts] stage {stage + 1} act {act + 1} PASS {sorted(s)}', flush=True)
    print('[finale-acts] PASS')


if __name__ == '__main__':
    main()
