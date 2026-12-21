"""Boss Rush Briar openings on the live ROM, plus a campaign control."""
from test_briar_crown import BLOOM, HEAD_X, HEAD_Y, run, shot_at
from test_boss_identity import addr, enter_boss

ALIGNED = (16, HEAD_Y)
OFF_AXIS = (16, 64)


def test_route(rush, hits):
    pb, boss = enter_boss(1, keep_open=True)
    try:
        pb.memory[addr('_rush_state')] = int(rush)
        pb.memory[boss + 14] = 200
        run(pb, boss, 40, OFF_AXIS)
        assert not pb.memory[BLOOM], 'idle opening'
        hp = pb.memory[boss + 14]

        def strike():
            shot = shot_at(pb, HEAD_X + 6, HEAD_Y + 6)
            run(pb, boss, 14, OFF_AXIS)
            pb.memory[shot] = pb.memory[shot + 1] = 0

        for i in range(hits):
            strike()
            assert pb.memory[boss + 14] == hp
            if i < 2:
                assert not pb.memory[BLOOM], 'opened early'
        if hits < 3:
            run(pb, boss, 75, ALIGNED)
        if not rush:
            assert not pb.memory[BLOOM], 'rush mechanic leaked into campaign'
            return
        assert pb.memory[BLOOM] > 10, (hits, pb.memory[BLOOM])
        strike()
        assert pb.memory[boss + 14] < hp, 'open heart rejected damage'
        run(pb, boss, 220, OFF_AXIS)
        assert not pb.memory[BLOOM], 'stuck open'
    finally:
        pb.stop(save=False)


if __name__ == '__main__':
    for count in (0, 2, 3):
        test_route(True, count)
        test_route(False, count)
    print('PASS Briar lure, combined, pummel and campaign controls')
