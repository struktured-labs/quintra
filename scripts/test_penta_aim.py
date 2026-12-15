#!/usr/bin/env python3
"""Controller-driven heading spike in a staged empty floor fixture."""
import hashlib
import json
import os
from pathlib import Path
from test_will_max import ROM, PLAYER as PL, addr, boot, clear_arena, player_shots
from perf_replay_compare import after_input_poll, symbols

sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
out = Path('builds') / f'penta-aim-{sha[:8]}'
out.mkdir(parents=True, exist_ok=True)
report = dict(rom_sha256=sha, records=[], fixture='Blank enemy table and flat floor; real directional/A inputs',
              script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
observe_parent = bool(os.environ.get('QUINTRA_AIM_OBSERVE_PARENT'))
directions = dict(up=(2,0,-1), right=(1,1,0), down=(0,0,1), left=(3,-1,0))

def signed(x):
    return x-256 if x>127 else x

def reset(pb):
    for key in ('a','b','up','down','left','right'):
        pb.button_release(key)
    pb.tick(3)
    clear_arena(pb)
    pb.memory[PL+42] = pb.memory[PL+48] = 0
    pb.memory[PL+15] = 0

def fresh_shot(pb):
    for e in player_shots(pb):
        pb.memory[e] = pb.memory[e+1] = 0
    # The fire cooldown is cleared between loop updates (watch_facing's
    # hook), not by a poke at the tick's end: a tick can end inside room.c's
    # `if (player.fire_cooldown) player.fire_cooldown--` with the old value
    # in A, and the store puts it back over the poke. With one-frame passes
    # every tick can end there (#1166: room_tick + 0x15dc, 20 frames running).
    pending['cooldown'] = True
    for _ in range(20):
        pb.tick()
        shots = player_shots(pb)
        if shots:
            pending['cooldown'] = False
            # #197 Claw Sword: Wolfkin's blade segments carry no velocity
            # (#369); its moving sword beam carries the aim.
            for e in shots:
                v = signed(pb.memory[e+10]), signed(pb.memory[e+11])
                if v != (0, 0):
                    return v
    pending['cooldown'] = False
    raise AssertionError('No A projectile')

# The facing byte as the last whole loop update left it. room.c's movement
# block writes each held axis to player.facing, then puts the previous
# heading back for an A-only diagonal; a tick can end between the two, so a
# raw read can catch the transient axis (#925 moved where Vespine's frame
# ends fell, and right/down read 'down'). The hook samples it after
# input_poll, between updates.
LOOP_START = after_input_poll(symbols(ROM))
seen = {}
pending = {'cooldown': False}


def watch_facing(pb):
    seen.clear()

    def at_loop_start(_):
        seen['facing'] = pb.memory[PL+13]
        if pending['cooldown']:
            pb.memory[PL+22] = 0
    pb.hook_register(LOOP_START >> 16, LOOP_START & 0xFFFF, at_loop_start, None)


def facing_now(pb):
    return seen.get('facing', pb.memory[PL+13])


def sync_loop(pb, limit=12):
    """Tick until a whole main-loop update has run after the press.

    A tick can return mid-update. The first update to finish may have read
    the joypad before the press, so wait for a second one, which began
    after it (#682 is the same race).
    """
    counter = addr('_loop_frame_counter')
    start = pb.memory[counter]
    for _ in range(limit):
        pb.tick()
        if (pb.memory[counter] - start) & 0xFF >= 2:
            return
    raise AssertionError('main loop did not advance')

try:
    for hero in range(5):
        pb = boot(hero)
        watch_facing(pb)
        try:
            for first, second in [('right','up'),('right','down'),('left','up'),('left','down'),
                                  ('up','left'),('up','right'),('down','left'),('down','right')]:
                reset(pb)
                facing, dx, dy = directions[first]
                pb.button_press(first); pb.tick(4)
                assert facing_now(pb) == facing
                # Each key must be read by its own loop update: if one update
                # lags across both presses, it sees A and the diagonal
                # together and never sees A held on the heading alone
                # (#646 moved where that lag falls).
                pb.button_press('a'); pb.tick(2); sync_loop(pb)
                pb.button_press(second); pb.tick(2)
                velocity = fresh_shot(pb)
                actual_facing = facing_now(pb)
                if not observe_parent:
                    assert actual_facing == facing, (hero,first,second,'diagonal overwrote heading')
                position = [pb.memory[PL+9] | pb.memory[PL+10]<<8,
                            pb.memory[PL+11] | pb.memory[PL+12]<<8]
                _, sx, sy = directions[second]
                assert velocity[0]*(dx+sx)>0 and velocity[1]*(dy+sy)>0, velocity
                if hero == 2 and first == 'right' and second == 'up':
                    pb.screen.image.save(str(out/'diagonal.png'))
                pb.button_release(first); pb.button_release(second); pb.tick(2)
                neutral = fresh_shot(pb)
                # Released diagonal keeps the 8-way aim, not the first cardinal.
                if not observe_parent:
                    assert (neutral[0]*(dx+sx)>0), neutral
                    assert (neutral[1]*(dy+sy)>0), neutral
                if hero == 2 and first == 'right' and second == 'up':
                    pb.screen.image.save(str(out/'neutral.png'))
                # A single held axis intentionally changes the heading.
                pb.button_press(second); pb.tick(4)
                assert facing_now(pb) == directions[second][0]
                report['records'].append(dict(hero=hero, first=first, diagonal=second,
                                               velocity=velocity, neutral=neutral,
                                               facing=actual_facing, position=position))
            # B and A+B retain the old vertical-priority movement heading.
            for buttons in [('b',), ('a','b'), ()]:
                reset(pb)
                pb.button_press('right'); pb.tick(4)
                for button in buttons: pb.button_press(button)
                pb.button_press('up'); pb.tick(8)
                assert facing_now(pb) == 2, (hero, buttons, 'changed non-A heading')
        finally:
            pb.stop(save=False)
    report['status'] = 'PARENT OBSERVATION' if observe_parent else 'PASS'
    print('[penta-aim]', report['status'], '40 cases, cardinal turns, B/chord/plain movement controls')
finally:
    (out/'capture.json').write_text(json.dumps(report, indent=2))
