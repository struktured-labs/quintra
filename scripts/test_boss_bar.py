#!/usr/bin/env python3
"""(Mini)boss HP overlay bar (#314, #277).

For a stage Colossus (Crystal, Ember's Cinder Rex, Blood Hydra) and the
return-leg Reaper hunt:
  * four bank-1 OBJ cells sit at the top right (screen 124..155, rows 2..9);
  * their fill reads ceil(hp * 32 / max), so Cinder Rex's 60-HP HUD segment
    (#277) now moves every 8 HP instead of every 60;
  * the bar disappears once the (mini)boss is gone.
"""
import math
import os

from test_boss_identity import EN, PL, enter_boss

BAR_TILE = 245
BAR_Y = 18
BAR_X = (132, 140, 148, 156)
SHOT_DIR = os.environ.get('QUINTRA_SHOT_DIR')


def bar_cells(pb):
    cells = []
    for i in range(40):
        y, x, tile, prop = (pb.memory[0xFE00 + i * 4 + k] for k in range(4))
        if BAR_TILE <= tile <= BAR_TILE + 8 and y == BAR_Y and x in BAR_X:
            assert prop & 0x08, ('bar cell reads VRAM bank 0', i, prop)
            cells.append((x, tile - BAR_TILE))
    return sorted(cells)


def tick(pb, n):
    for _ in range(n):
        pb.memory[PL + 15] = 120
        pb.memory[PL + 2] = max(pb.memory[PL + 2], 6)
        pb.tick()


def check_bar(pb, boss, label):
    # Wait for the max-HP latch and the first poll that uploads and shows
    # the bar; some Colossi latch on their very first tick.
    for _ in range(600):
        if pb.memory[boss + 23] and len(bar_cells(pb)) == 4:
            break
        tick(pb, 1)
    max_hp = pb.memory[boss + 23]
    assert max_hp, f'{label}: boss never latched max HP'
    # The bar art is uploaded to VRAM bank 1 when the bar first shows.
    full = bytes(pb.memory[1, 0x8000 + (BAR_TILE + 8) * 16:0x8000 + (BAR_TILE + 9) * 16])
    assert full[4:6] == b'\xff\x00', (label, 'bank-1 full tile art missing', full.hex())
    seen = []
    for hp in (max_hp, max_hp * 3 // 4, max_hp // 2, max_hp // 4, 1):
        pb.memory[boss + 14] = hp
        tick(pb, 4)
        cells = bar_cells(pb)
        assert [x for x, _ in cells] == list(BAR_X), (label, hp, 'bar cells', cells)
        fill = sum(f for _, f in cells)
        expected = min(32, math.ceil(hp * 32 / max_hp))
        assert fill == expected, (label, hp, max_hp, fill, expected)
        # Fill runs left to right: no partial cell before a full one.
        fills = [f for _, f in cells]
        assert fills == sorted(fills, reverse=True), (label, fills)
        seen.append(fill)
        if SHOT_DIR and hp == max_hp // 2:
            pb.screen.image.resize((480, 432), 0).save(
                os.path.join(SHOT_DIR, f'boss-bar-{label}.png'))
    return max_hp, seen


def check_stage(stage, label):
    pb, boss = enter_boss(stage, keep_open=True)
    max_hp, seen = check_bar(pb, boss, label)
    if stage == 2:
        # The Kilnback act starts the generic cells at 24, inside the Tide
        # Vortex range (24..35). Cast a real Picsean MAX vortex: it must
        # draw after the bar, never over it.
        from test_boss_identity import addr
        pb.memory[PL + 0] = 3
        pb.memory[PL + 42] = 90
        pb.memory[PL + 48] = 1
        pb.memory[addr('_picsean_vortex_slow_charge')] = 0
        pb.button_press('right')
        pb.button_press('a')
        for _ in range(30):
            tick(pb, 1)
            if pb.memory[addr('_picsean_vortex_ticks')]:
                break
        pb.button_release('a')
        pb.button_release('right')
        drew = 0
        for _ in range(12):
            tick(pb, 1)
            drew += any(pb.memory[0xFE00 + k * 4]
                        and pb.memory[0xFE00 + k * 4 + 2] in range(200, 204)
                        for k in range(24, 36))
            assert len(bar_cells(pb)) == 4, ('Tide Vortex covered the bar', bar_cells(pb))
        assert drew, 'Tide Vortex never drew; the overlap check is vacuous'
        pb.memory[addr('_picsean_vortex_ticks')] = 0
        tick(pb, 2)
        # #277: one 60-HP HUD segment of Cinder Rex spans eight bar steps.
        pb.memory[boss + 14] = 120
        tick(pb, 4)
        before = sum(f for _, f in bar_cells(pb))
        pb.memory[boss + 14] = 112
        tick(pb, 4)
        after = sum(f for _, f in bar_cells(pb))
        assert after < before, ('Cinder bar did not move for 8 HP', before, after)
    pb.memory[boss] = pb.memory[boss + 1] = 0
    tick(pb, 4)
    assert not bar_cells(pb), (label, 'bar outlived the boss')
    pb.stop(save=False)
    print(f'[boss-bar] {label} max={max_hp} fills={seen}')


def check_hunt():
    from test_return_miniboss import SEED, TARGET, return_cell
    from test_stage_archetypes import RS, generated_room
    cell = return_cell(0)
    result = {}

    def prepare(pb, _):
        pb.memory[RS + 23] |= 1
        pb.memory[RS + 53] |= 1 << cell

    def inspect(pb, _):
        target = EN + pb.memory[TARGET] * 28
        result['max'], result['fills'] = check_bar(pb, target, 'reaper-hunt')

    generated_room(0, SEED, local_room=cell, pre_cross=prepare, probe=inspect)
    print(f"[boss-bar] reaper-hunt max={result['max']} fills={result['fills']}")


if __name__ == '__main__':
    check_stage(0, 'crystal')
    check_stage(2, 'cinder')
    check_stage(7, 'hydra')
    check_hunt()
    print('[boss-bar] PASS overlay bar tracks HP for Colossi and the hunt, hides after')
