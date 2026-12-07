#!/usr/bin/env python3
"""One enemy meter, and the Will bar stays the Will bar (#556).

Playtest: in a mini-boss fight the HUD showed two enemy meters. The WINDOW
lane (cols 12..15, the Will meter's home) turned into a four-segment boss
bar while the #314 overlay bar drew at the top right of the playfield.

Contract, for a stage Colossus, the compact dungeon mini-boss (a Warden
Sentinel; late table-driven mini-bosses are the same entity) and the
stage 6+ Bellwarden:
  * the overlay bar (four bank-1 OBJ cells, top right) is shown;
  * the WINDOW lane still reads the Will meter: a level digit and three
    bar cells on the Will palette (5), never the old boss lane (palette 7).
In an ordinary room with no boss the overlay stays hidden, and Corvin's HP
reveal (perk 3) reads its target on the overlay bar, not in the Will lane.

  QUINTRA_SHOT_DIR=dir python scripts/test_hud_single_enemy_meter.py
"""
import os
import sys

from test_boss_bar import bar_cells
from test_boss_identity import EN, PL, enter_boss
from test_late_minibosses import boot, warden_of

SHOT_DIR = os.environ.get('QUINTRA_SHOT_DIR')
# Capture-only "before" runs: report lane failures instead of stopping.
SOFT = os.environ.get('QUINTRA_556_SOFT') == '1'
HUD_DIGIT_0, HUD_BAR_FULL, HUD_BAR_EMPTY = 9, 26, 27
WILL_PAL = 5
LANE = 0x9C00 + 12


def tick(pb, n):
    for _ in range(n):
        pb.memory[PL + 15] = 120          # i-frames: keep the hero standing
        pb.memory[PL + 2] = max(pb.memory[PL + 2], 6)
        pb.tick()


def lane(pb):
    tiles = [pb.memory[LANE + k] for k in range(4)]
    pals = [pb.memory[1, LANE + k] & 7 for k in range(4)]
    return tiles, pals


def assert_will_lane(pb, label):
    tiles, pals = lane(pb)
    ok = (HUD_DIGIT_0 <= tiles[0] <= HUD_DIGIT_0 + 9
          and all(t in (HUD_BAR_FULL, HUD_BAR_EMPTY) for t in tiles[1:])
          and all(p == WILL_PAL for p in pals))
    msg = f'{label}: WINDOW lane is not the Will meter: tiles={tiles} pals={pals}'
    if SOFT and not ok:
        print('[hud-556] FAIL (soft)', msg)
        return
    assert ok, msg


def shot(pb, name):
    if SHOT_DIR:
        os.makedirs(SHOT_DIR, exist_ok=True)
        pb.screen.image.resize((480, 432), 0).save(
            os.path.join(SHOT_DIR, f'hud-556-{name}.png'))


def check_fight(pb, boss, label):
    """Overlay shown and Will lane intact for the whole fight window."""
    for _ in range(600):
        if len(bar_cells(pb)) == 4:
            break
        tick(pb, 1)
    assert len(bar_cells(pb)) == 4, f'{label}: overlay HP bar never showed'
    hp0 = pb.memory[boss + 14]
    for frac in (1.0, 0.5, 0.2):
        pb.memory[boss + 14] = max(1, int(hp0 * frac))
        tick(pb, 6)
        assert len(bar_cells(pb)) == 4, (label, frac, 'overlay bar dropped')
        if frac == 0.5:
            shot(pb, label)
        assert_will_lane(pb, f'{label} at {int(frac * 100)}% HP')
    print(f'[hud-556] {label}: overlay bar only, Will lane intact')


def check_colossus():
    pb, boss = enter_boss(0, keep_open=True)
    check_fight(pb, boss, 'colossus')
    pb.stop(save=False)


def check_miniboss(stage, label):
    pb = boot(stage)
    tick(pb, 30)
    boss = warden_of(pb)
    assert boss is not None, f'{label}: no Warden in the mini-boss room'
    check_fight(pb, boss, label)
    pb.stop(save=False)


def check_regular_rooms():
    """No boss: no overlay. Corvin: the overlay is his HP reveal."""
    from test_corvin_hp_bar import corvin_skeleton_room
    pb, enemy = corvin_skeleton_room(class_down=0)   # Wolfkin
    tick(pb, 8)
    assert not bar_cells(pb), ('regular room shows an enemy meter', bar_cells(pb))
    assert_will_lane(pb, 'regular room')
    pb.stop(save=False)
    print('[hud-556] regular room: no enemy meter, Will lane intact')

    pb, enemy = corvin_skeleton_room(class_down=2)   # Corvin
    tick(pb, 8)
    cells = bar_cells(pb)
    shot(pb, 'corvin-reveal')
    assert_will_lane(pb, 'Corvin regular room')
    assert len(cells) == 4, ('Corvin HP reveal missing from the overlay', cells)
    pb.stop(save=False)
    print('[hud-556] Corvin: HP reveal on the overlay, Will lane intact')


def main():
    check_colossus()
    check_miniboss(0, 'miniboss-warden')
    check_miniboss(6, 'miniboss-bellwarden')
    check_regular_rooms()
    print('[hud-556] PASS one enemy meter (overlay), Will lane untouched')


if __name__ == '__main__':
    sys.exit(main())
