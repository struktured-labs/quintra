#!/usr/bin/env python3
"""#318: Blood Hydra and Void Lord are four-act fights.

Live ROM. For each act the boss HP is set to the act's threshold
(full, 3/4, 1/2, 1/4). The test checks that the phase byte reaches
act + 1, that boss_act / boss_phase hold the right values, and that the
act's own volley shows up:

  Hydra  I: base stack only     II: Three Heads lanes
         III: + Bloodtide arcs  IV: heads and arcs in one cast
  Void   I: World Collapse only II: Rift Lances (fast lanes)
         III: Gravity Well (slow lanes)  IV: lances and well per cycle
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
            if stage == 7:
                if act == 0:
                    assert not lanes, (stage, act, s)
                else:
                    assert 2 in lanes, ('Three Heads missing', act, s)
                if act >= 2:
                    assert 1 in arcs, ('Bloodtide missing', act, s)
            else:
                if act == 0:
                    assert not lanes, (stage, act, s)
                if act in (1, 3):
                    assert 2 in lanes, ('Rift Lances missing', act, s)
                if act >= 2:
                    assert 1 in lanes, ('Gravity Well missing', act, s)
            print(f'[finale-acts] stage {stage + 1} act {act + 1} PASS {sorted(s)}', flush=True)
    print('[finale-acts] PASS')


if __name__ == '__main__':
    main()
