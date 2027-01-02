#!/usr/bin/env python3
"""#2096: the trap mini-bosses keep moving and never stay pinned on a wall.

The hunt's trap mini-boss is the Stage Reaper entity, moved by its own stalk
(stages 1, 4, 7) or by the return variants (enemy_patterns.c): variant 1 on
stages 2, 5, 8 (the stage-2 eye of the report), variant 2 on 3, 6. For each
stage the fixture clears a patch of the live hunt court and builds layouts
around the body, with the hero parked and kept alive:

  open    no walls: it must visit at least MIN_CELLS 8-px cells in 10 s
  hedge   a wall row square between it and the hero (the report's shot)
  pocket  a cup open away from the hero: no step toward them exists
  corner  an L of walls on the hero's side of it

In the three walled layouts the hero is 80 px or more away across the wall.
It must leave its first 8-px box within ESCAPE_BY frames and get to the
hero's side of the wall (round it, or by a blink) within WALLED_FRAMES, and no run of its stalk phase (ai_data[2] == 0) may pass
MAX_STALL frames without an 8-px move. The tell, cast, volley and rest
phases stand still on purpose and do not count, nor does touching the hero
(who is parked and cannot be hurt here).
"""
import sys

from quintra_tmp import tmp_path  # never /tmp (#1073)
from test_return_miniboss import SEED, TARGET, return_cell
from test_stage_archetypes import EN, PL, RS, TM, addr, generated_room, put16

FLOOR, WALL = 1, 2
AI = 17                 # entity offset of ai_data[0] (the content id)
HUG = 24                # touching the parked hero is arriving, not a stall
ENT_PROJ, ENT_ENEMY = 1, 2
MIN_CELLS = 8
ESCAPE_BY = 150
MAX_STALL = 72          # the watchdog's 40 + 16 tick warning, and a margin
WALLED_FRAMES = 900     # the Reaper stalks about a third of the time
OPEN_FRAMES = 600
STAGES = range(8)       # Reaper 1, 4, 7; variant 1: 2, 5, 8; variant 2: 3, 6

# (name, body px, hero px, wall tiles)
def _row(y, x0, x1):
    return [(x, y) for x in range(x0, x1 + 1)]


def _col(x, y0, y1):
    return [(x, y) for y in range(y0, y1 + 1)]


# The walled layouts keep the hero 80 px or more away across the wall;
# `past` says the body has got round it (or blinked) to the hero's side.
def _clear_of(x0, x1):
    """Below wall row 8 (px 64..71), or wholly beside px x0..x1."""
    return lambda x, y: y >= 72 or x + 15 < x0 or x > x1


LAYOUTS = [
    ("open", (64, 40), (64, 96), [], None),
    ("hedge", (64, 24), (64, 108), _row(8, 5, 12), _clear_of(40, 103)),
    ("pocket", (64, 32), (68, 108), _row(8, 6, 11) + _col(5, 3, 8) + _col(12, 3, 8),
     _clear_of(40, 103)),
    ("corner", (96, 32), (136, 108), _col(14, 2, 8) + _row(8, 10, 14),
     _clear_of(80, 119)),
]


def s16(lo, hi):
    v = lo | hi << 8
    return v - 0x10000 if v & 0x8000 else v


def check_stage(stage):
    cell = return_cell(stage)
    failures = []
    try:
        blinks_addr = addr('_boss_unstick_blinks')
    except Exception:   # a cart from before #2096: no counter to read
        blinks_addr = None

    def prepare(pb, _):
        pb.memory[RS + 23] |= (1 << stage) & 0xFF
        pb.memory[RS + 53] |= 1 << cell

    def inspect(pb, _):
        slot = pb.memory[TARGET]
        t = EN + slot * 28
        assert pb.memory[t] == ENT_ENEMY and pb.memory[t + 17] == 34, (
            'no hunt target', stage, pb.memory[t], pb.memory[t + 17])

        def clear_others():
            # Keep the court to the body alone: the escort and every shot.
            for i in range(32):
                e = EN + i * 28
                if i != slot and pb.memory[e] in (ENT_PROJ, ENT_ENEMY):
                    pb.memory[e] = pb.memory[e + 1] = 0

        ww, wh = addr('_room_world_width'), addr('_room_world_height')
        world = (pb.memory[ww], pb.memory[wh])
        for name, (bx, by), (hx, hy), walls, past in LAYOUTS:
            # A scrolling court ticks only the bodies on camera (entity.c),
            # and the camera follows the hero: with them 80 px apart it
            # would leave the body asleep. The walled layouts live in the
            # court's first screen, so make the court that one screen.
            pb.memory[ww], pb.memory[wh] = (160, 136) if walls else world
            for y in range(2, 16):
                for x in range(2, 19):
                    pb.memory[TM + y * 20 + x] = FLOOR
            for x, y in walls:
                pb.memory[TM + y * 20 + x] = WALL
            clear_others()
            put16(pb, t + 3, bx)
            put16(pb, t + 7, by)
            pb.memory[t + AI + 2] = 0      # the stalk phase
            pb.memory[t + AI + 3] = 96     # its timer
            pb.memory[t + AI + 5] = 0      # no title-card truce
            frames = OPEN_FRAMES if not walls else WALLED_FRAMES
            blinks0 = pb.memory[blinks_addr] if blinks_addr else 0
            cells, anchor = set(), (bx, by)
            stall = longest = 0
            escaped = reached = None
            for f in range(frames):
                pb.memory[PL + 2] = pb.memory[PL + 1]
                pb.memory[PL + 15] = 120
                put16(pb, PL + 9, hx)
                put16(pb, PL + 11, hy)
                clear_others()
                pb.tick()
                assert pb.memory[t] == ENT_ENEMY, ('body died', stage, name)
                x = s16(pb.memory[t + 3], pb.memory[t + 4])
                y = s16(pb.memory[t + 7], pb.memory[t + 8])
                cells.add((x // 8, y // 8))
                if reached is None and past and past(x, y):
                    reached = f
                if abs(x - anchor[0]) >= 8 or abs(y - anchor[1]) >= 8:
                    anchor = (x, y)
                    stall = 0
                    if escaped is None:
                        escaped = f
                elif (pb.memory[t + AI + 2] == 0
                      and abs(x - hx) + abs(y - hy) >= HUG):
                    stall += 1
                    longest = max(longest, stall)
            pb.memory[ww], pb.memory[wh] = world
            blinks = ((pb.memory[blinks_addr] - blinks0) & 0xFF) if blinks_addr else None
            row = dict(stage=stage + 1, layout=name, cells=len(cells),
                       escaped=escaped, reached=reached, longest_stall=longest, blinks=blinks,
                       end=(x, y))
            print('[boss-unstick]', row, flush=True)
            if not walls:
                if len(cells) < MIN_CELLS:
                    failures.append(('too static', row))
            else:
                if escaped is None or escaped > ESCAPE_BY:
                    failures.append(('pinned', row))
                if reached is None:
                    failures.append(('never round the wall', row))
                    pb.screen.image.save(tmp_path(
                        f'quintra-boss-unstick-s{stage + 1}-{name}.png'))
            if longest > MAX_STALL:
                failures.append(('stalled', row))

    generated_room(stage, SEED, local_room=cell, pre_cross=prepare, probe=inspect)
    return failures


if __name__ == '__main__':
    stages = [int(a) - 1 for a in sys.argv[1:]] or list(STAGES)
    bad = []
    for st in stages:
        bad += check_stage(st)
    for b in bad:
        print('[boss-unstick] FAIL', b)
    assert not bad, f'{len(bad)} trap mini-boss layouts pinned or static'
    print(f'[boss-unstick] PASS stages {[s + 1 for s in stages]}: '
          f'{len(LAYOUTS)} layouts each, >= {MIN_CELLS} cells in 10 s open, '
          f'free of walls within {ESCAPE_BY} frames and round them, '
          f'no stalk stall over {MAX_STALL}')
