#!/usr/bin/env python3
"""(Mini)boss HP overlay bar (#314, #277, #569).

For a stage Colossus (Crystal, Ember's Cinder Rex, Blood Hydra), a stage
Warden mini-boss and the return-leg Reaper hunt:
  * four bank-1 OBJ cells sit at the top right (screen 124..155, rows 2..9):
    a boss emblem, then six gem pips (#569, 8-bit pips instead of a smooth
    fill), two per cell;
  * the pips read ceil(hp * 12 / max) half pips, emptying right to left, so
    Cinder Rex's 60-HP HUD segment (#277) still spans several steps;
  * the bar disappears once the (mini)boss is gone;
  * it shows its own art again after the Pack or the map (both reload the
    odd shot art into the same bank-1 tiles on the way back).
Regular monsters never get the bar (test_corvin_hp_bar.py).
"""
import math
import os

from test_boss_identity import EN, PL, enter_boss

BAR_TILE = 245
BAR_TILES = 6            # emblem + five pip-pair tiles (4..0 half steps)
STEPS = 12
BAR_Y = 18
BAR_X = (132, 140, 148, 156)
SHOT_DIR = os.environ.get('QUINTRA_SHOT_DIR')


def bar_cells(pb):
    """(x, tile offset) of each visible bar cell, left to right."""
    cells = []
    for i in range(40):
        y, x, tile, prop = (pb.memory[0xFE00 + i * 4 + k] for k in range(4))
        if BAR_TILE <= tile < BAR_TILE + BAR_TILES and y == BAR_Y and x in BAR_X:
            assert prop & 0x08, ('bar cell reads VRAM bank 0', i, prop)
            cells.append((x, tile - BAR_TILE))
    return sorted(cells)


def pip_steps(cells):
    """Half steps shown by each pip cell (4..0), left to right."""
    assert cells and cells[0][1] == 0, ('bar does not start with the emblem', cells)
    assert all(1 <= t <= 5 for _, t in cells[1:]), ('emblem tile in a pip cell', cells)
    return [5 - t for _, t in cells[1:]]


def bar_fill(pb):
    """Half pips the bar shows (0 when hidden)."""
    cells = bar_cells(pb)
    return sum(pip_steps(cells)) if cells else 0


def tick(pb, n):
    for _ in range(n):
        pb.memory[PL + 15] = 120
        pb.memory[PL + 2] = max(pb.memory[PL + 2], 6)
        pb.tick()


def check_bar(pb, boss, label, latched=True):
    # Wait for the max-HP latch and the first poll that uploads and shows
    # the bar; some Colossi latch on their very first tick. A Warden has no
    # max-HP byte (latched=False): the bar latches the HP it first sees.
    for _ in range(600):
        if (pb.memory[boss + 23] or not latched) and len(bar_cells(pb)) == 4:
            break
        tick(pb, 1)
    max_hp = pb.memory[boss + 23] if latched else pb.memory[boss + 14]
    assert max_hp and len(bar_cells(pb)) == 4, f'{label}: bar never showed with a max HP'
    # The bar art (boss_bar_art.h) is uploaded to VRAM bank 1 when the bar
    # first shows: every tile, emblem and pip pairs, byte for byte.
    vram = bytes(pb.memory[1, 0x8000 + BAR_TILE * 16:0x8000 + (BAR_TILE + BAR_TILES) * 16])
    assert vram == art_bytes(), (label, 'bank-1 bar art missing or stale', vram.hex())
    seen = []
    for hp in (max_hp, max_hp * 3 // 4, max_hp // 2, max_hp // 4, 1):
        pb.memory[boss + 14] = hp
        tick(pb, 4)
        cells = bar_cells(pb)
        assert [x for x, _ in cells] == list(BAR_X), (label, hp, 'bar cells', cells)
        steps = pip_steps(cells)
        fill = sum(steps)
        expected = min(STEPS, math.ceil(hp * STEPS / max_hp))
        assert fill == expected, (label, hp, max_hp, fill, expected)
        # Pips empty right to left: no partial cell before a full one.
        assert steps == sorted(steps, reverse=True), (label, steps)
        seen.append(fill)
        if SHOT_DIR and hp == max_hp // 2:
            pb.screen.image.resize((480, 432), 0).save(
                os.path.join(SHOT_DIR, f'boss-bar-{label}.png'))
    return max_hp, seen


def check_menu_round_trip(pb, boss, label):
    """The Pack (START) and the map (SELECT) leave the room and come back
    through its resume path, which reloads the odd shot art into bank-1
    OBJ 245..251. The bar must show its own art again afterwards."""
    from test_boss_identity import addr
    scr = addr('_loop_current_screen')
    room = pb.memory[scr]
    for button in ('start', 'select'):
        pb.button_press(button)
        tick(pb, 4)
        pb.button_release(button)
        for _ in range(120):
            tick(pb, 1)
            if pb.memory[scr] != room:
                break
        assert pb.memory[scr] != room, (label, button, 'menu never opened')
        tick(pb, 20)
        for close in (button, 'b'):
            pb.button_press(close)
            tick(pb, 4)
            pb.button_release(close)
            for _ in range(60):
                tick(pb, 1)
                if pb.memory[scr] == room:
                    break
            if pb.memory[scr] == room:
                break
        assert pb.memory[scr] == room, (label, button, 'menu never closed')
        tick(pb, 30)
        assert pb.memory[boss + 14], (label, button, 'boss died during the check')
        vram = bytes(pb.memory[1, 0x8000 + BAR_TILE * 16:0x8000 + (BAR_TILE + BAR_TILES) * 16])
        assert vram == art_bytes(), (label, button, 'bar art overwritten after the menu', vram.hex())
        assert len(bar_cells(pb)) == 4, (label, button, 'bar cells after the menu', bar_cells(pb))


def check_stage(stage, label):
    # Ember's bar steps are checked on the authored 240-HP fight (#661).
    # The Hydra's acts refill its core on Normal (#1584: HY_PHASE_HP), so an
    # HP written across an act line reads back higher. Easy skips the refill;
    # the bar is a fraction of the latched maximum either way.
    pb, boss = enter_boss(stage, keep_open=True, authored_hp=240 if stage == 2 else None,
                          easy=stage == 7)
    max_hp, seen = check_bar(pb, boss, label)
    if stage == 0:
        check_menu_round_trip(pb, boss, label)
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
        # #277: one 60-HP HUD segment of Cinder Rex spans several half pips.
        step_hp = math.ceil(max_hp / STEPS)
        pb.memory[boss + 14] = 120
        tick(pb, 4)
        before = bar_fill(pb)
        pb.memory[boss + 14] = 120 - step_hp
        tick(pb, 4)
        after = bar_fill(pb)
        assert after < before, ('Cinder bar did not move for one step', step_hp, before, after)
        assert 60 * STEPS // max_hp >= 2, ('a 60-HP segment spans under two steps', max_hp)
    pb.memory[boss] = pb.memory[boss + 1] = 0
    tick(pb, 4)
    assert not bar_cells(pb), (label, 'bar outlived the boss')
    pb.stop(save=False)
    print(f'[boss-bar] {label} max={max_hp} fills={seen}')


def art_bytes():
    """The bar's tile bytes, parsed from the generated boss_bar_art.h."""
    import re
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / 'src/render/boss_bar_art.h').read_text()
    body = re.search(r'boss_bar_art\[\d+\] = \{(.*?)\};', src, re.S).group(1)
    data = bytes(int(v, 16) for v in re.findall(r'0x([0-9A-Fa-f]{2})', body))
    assert len(data) == BAR_TILES * 16, len(data)
    return data


def check_warden(stage, label):
    """A stage Warden mini-boss gets the same bar."""
    from test_late_minibosses import boot, warden_of
    pb = boot(stage)
    boss = warden_of(pb)
    assert boss is not None, (label, 'no Warden in the warden room')
    max_hp, seen = check_bar(pb, boss, label, latched=False)
    pb.memory[boss] = pb.memory[boss + 1] = 0
    tick(pb, 4)
    assert not bar_cells(pb), (label, 'bar outlived the mini-boss')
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
    check_warden(0, 'warden-crystal')
    check_hunt()
    print('[boss-bar] PASS pip bar tracks HP for Colossi, Wardens and the hunt, survives the Pack and map, hides after')
