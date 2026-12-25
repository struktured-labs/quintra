#!/usr/bin/env python3
"""Return-leg Reaper hunt respec (#315).

* The mortal scythe is not cut by player weapons: a physical (shot-cutting)
  stroke laid across it every frame leaves it flying.
* The scythe aims at the hero when it is released, on a 16-way grid, so an
  off-axis stand-off spot is no longer outside its lane.
* The hunt escort adds larger Facet Rams (1 Easy / 2 Normal) on top of the
  Hornet swarm.
* #284 stage ramp, by tier (stages 1-3, 4-6, 7-9): the Normal mortal cast
  adds a +-90 degree flank pair, then a +-135 degree rear pair (3/5/7
  lanes; the added lanes fly straight and never split), and the Hornet
  escort grows 6/6/7 (Easy 4/4/5). Easy keeps its three-lane cast.
"""
import os

from test_return_miniboss import TARGET, TIMER, return_cell, tick
from test_stage_archetypes import EN, PL, RS, TM, generated_room, put16

SEED = 0x7A11BEEF
ENEMY_HORNET = 2
ENEMY_FACET_RAM = 33
PROJ_AUX_MORTAL_SCYTHE = 0xE1


def find_scythe(pb):
    for i in range(32):
        e = EN + i * 28
        if pb.memory[e] == 1 and pb.memory[e + 1] & 1 \
                and pb.memory[e + 23] == PROJ_AUX_MORTAL_SCYTHE:
            return e
    return None


def signed(v):
    return v - 256 if v >= 128 else v


def tier(stage):
    return 2 if stage >= 6 else 1 if stage >= 3 else 0


def hostile_shots(pb):
    return {EN + i * 28 for i in range(32)
            if pb.memory[EN + i * 28] == 1 and pb.memory[EN + i * 28 + 1] & 1
            and not pb.memory[EN + i * 28 + 1] & 0x10
            and pb.memory[EN + i * 28 + 23] != 0xD1}      # not the stage's company (#1766)


def check(easy, stage=0):
    cell = return_cell(stage)
    results = {}

    def prepare(pb, _):
        pb.memory[RS + 26] = easy
        pb.memory[RS + 23] |= 1 << stage
        pb.memory[RS + 53] |= 1 << cell

    def inspect(pb, _):
        target = EN + pb.memory[TARGET] * 28
        assert pb.memory[target + 17] == 34, 'hunt target is not the Reaper'
        for y in range(3, 13):
            for x in range(3, 17):
                pb.memory[TM + y * 20 + x] = 1
        put16(pb, target + 3, 80)
        put16(pb, target + 7, 64)
        # #1298: bring the camera to the staging spot. A return cell can be a
        # scrolling room whose camera sits right of x 80; the Reaper then
        # ticked off screen only because ai_data[3] = 1 below read as the
        # Colossus flag. An ordinary off-screen body does not tick.
        from test_will_max import addr as symbol
        pb.memory[symbol("_room_camera_x")] = 0     # u8 each
        pb.memory[symbol("_room_camera_y")] = 0
        # Hero centre 40 px right and 16 px below the Reaper's casting point:
        # an off-axis spot the old eight-way cast could only miss.
        put16(pb, PL + 9, 117)
        put16(pb, PL + 11, 78)
        pb.memory[PL + 2] = 200
        pb.memory[target + 22] = 0          # title-card truce over
        pb.memory[target + 19] = 1          # mortal cast
        pb.memory[target + 20] = 1          # releases next tick
        pb.memory[target + 21] = 2          # cast began facing east
        put16(pb, TIMER, 200)               # escort stays home for now
        # Measure the pattern, not the room: retire bystanders so the
        # projectile budget guard cannot thin the fan.
        for i in range(32):
            e = EN + i * 28
            if e != target and pb.memory[e + 1] & 1:
                pb.memory[e + 1] = 0
        before = hostile_shots(pb)
        scythe = None
        for _ in range(3):
            pb.memory[target + 18] = 0      # hold its stalk step
            put16(pb, target + 3, 80)
            put16(pb, target + 7, 64)
            tick(pb, 1)
            scythe = find_scythe(pb)
            if scythe:
                break
        assert scythe, 'Reaper never released the scythe'
        # A busy update can span the frame boundary, so the cast may still be
        # spawning lanes when the frame that showed the scythe ends.
        tick(pb, 1)
        results['lanes'] = len(hostile_shots(pb) - before)
        lanes = 3 if easy else 3 + 2 * tier(stage)
        assert results['lanes'] == lanes, ('mortal cast lanes', stage, results)
        results['aim'] = (signed(pb.memory[scythe + 10]),
                          signed(pb.memory[scythe + 11]))
        assert results['aim'] == (2, 1), ('scythe ignored the off-axis hero', results['aim'])

        # Lay a fresh physical stroke (the shot-cutting kind) over it each
        # frame. Player i-frames are pinned by tick(), so it never connects.
        cutter = next(EN + i * 28 for i in range(32) if pb.memory[EN + i * 28] == 0)
        for _ in range(6):
            for n in range(28):
                pb.memory[cutter + n] = 0
            pb.memory[cutter] = 1
            pb.memory[cutter + 1] = 0x17
            pb.memory[cutter + 3] = pb.memory[scythe + 3]
            pb.memory[cutter + 4] = pb.memory[scythe + 4]
            pb.memory[cutter + 7] = pb.memory[scythe + 7]
            pb.memory[cutter + 8] = pb.memory[scythe + 8]
            pb.memory[cutter + 12] = 28
            pb.memory[cutter + 14] = 4
            pb.memory[cutter + 16] = 30
            pb.memory[cutter + 19] = 1      # physical: cuts hostile shots
            pb.memory[cutter + 25] = 0x88
            pb.memory[cutter + 26] = 4
            tick(pb, 1)
            assert find_scythe(pb) == scythe, 'a player weapon cut the mortal scythe'

        # Escort: unchanged Hornets plus the larger Facet Rams.
        pb.memory[target + 24] = 0
        put16(pb, PL + 9, 40)
        put16(pb, PL + 11, 64)
        put16(pb, TIMER, 31)
        tick(pb, 100)
        kinds = [pb.memory[EN + i * 28 + 17] for i in range(32)
                 if pb.memory[EN + i * 28] == 2]
        results['hornets'] = kinds.count(ENEMY_HORNET)
        results['rams'] = kinds.count(ENEMY_FACET_RAM)
        hornets = (4 if easy else 6) + (tier(stage) >> 1)
        assert results['hornets'] == hornets, ('hornet escort', stage, results)
        assert results['rams'] == (1 if easy else 2), ('missing Facet Ram escort', results)
        shot_dir = os.environ.get('QUINTRA_SHOT_DIR')
        if shot_dir:
            tick(pb, 40)
            pb.screen.image.resize((480, 432), 0).save(
                os.path.join(shot_dir, f"reaper-escort-{'easy' if easy else 'normal'}.png"))

    generated_room(stage, SEED, local_room=cell, pre_cross=prepare, probe=inspect)
    return results


if __name__ == '__main__':
    for stage in (0, 3, 6):
        for easy in (0, 1):
            r = check(easy, stage)
            print('[reaper-respec] stage', stage + 1,
                  'easy' if easy else 'normal', r)
    print('[reaper-respec] PASS uncuttable scythe, 16-way release aim, Facet Ram '
          'escort, per-stage cast lanes and Hornet escort (#284)')
