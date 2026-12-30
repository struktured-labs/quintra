#!/usr/bin/env python3
"""Measure hits-to-kill for every stage Colossus (#323).

Live ROM, headless. The Colossus is held in its phase-transition freeze
(no motion, no volleys, no regen) and the hero stands below its core,
facing north, tapping A every 6 frames. A "hit" is one HP drop on the
boss; "presses" counts A presses until the kill. The class is picked at
class select; ATK is the stage-state progression value or poked.

Usage: measure_boss_hits.py [--stages 0,1,...] [--classes 0,1,..] [--atk 0,15] [--will]
Prints one JSON row per run and writes tmp/boss-hits-<sha8>.json.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

from make_stage_states import (advance_to_boss, advance_to_sanctuary,
                               boot_to_stage, select_rom_topology,
                               symbol_addresses)
from test_boss_identity import PL, ROM, addr, authored_fight, put16
from quintra_harkstone import keep_open

ROOT = Path(__file__).resolve().parent.parent
CLASSES = ['Wolfkin', 'Sauran', 'Corvin', 'Picsean', 'Vespine']


def enter(stage, class_id):
    select_rom_topology(ROM)
    a = symbol_addresses(ROM)
    pb, _, _ = boot_to_stage(ROM, a, stage, 'normal', class_id)
    advance_to_sanctuary(pb, a, stage)
    advance_to_boss(pb, a, stage)
    en = a['_entities']
    bosses = [en + i * 28 for i in range(32) if pb.memory[en + i * 28] == 2
              and pb.memory[en + i * 28 + 1] & 1 and pb.memory[en + i * 28 + 20] & 1]
    assert len(bosses) == 1, (stage, bosses)
    return pb, bosses[0]


WILL_OFFSET, LEVEL_OFFSET, WILL_MAX = 42, 48, 90
# #1306: only a living head takes the huge Blood Hydra's hits, so its hero
# stands under the middle head (it never withers, and in the freeze it idles
# at its rest). Head state: x, y, state, timer per head in borrowed scratch.
HYDRA_STAGE = 7
SCRATCH_OFFSET = int(re.search(
    r"SCRATCH_GOLEM\s+\(\(u8 \*\)reach_queue \+ (\d+)\)",
    (ROOT / 'src/game/spawn_reach.h').read_text()).group(1))


def measure(stage, class_id, atk, frames=3600, will=False, phase=0):
    """atk 0 keeps the stage-state progression ATK. will=True refills Will
    before every press, so each press is that class's full-Will MAX. phase
    ticks that many frames first, so the 6-frame press cadence lands on
    other game frames."""
    pb, boss = enter(stage, class_id)
    keep_open(pb, stage)          # Harkstone (#1445): measure hits, not armour
    for _ in range(phase):
        pb.tick()
    try:
        for _ in range(300):
            if pb.memory[boss + 23]:
                break
            pb.tick()
        # The guard is measured on the authored fight (#661 trims stages 1-3).
        authored_fight(pb, boss, stage)
        top = pb.memory[boss + 23] or pb.memory[boss + 14]
        base_atk = pb.memory[PL + 5]
        bx = pb.memory[boss + 3] | pb.memory[boss + 4] << 8
        by = pb.memory[boss + 7] | pb.memory[boss + 8] << 8
        hits = presses = 0
        last = pb.memory[boss + 14]
        drops = []
        frame = 0
        # Hold Up so every class aims north; the hero is re-pinned each frame.
        head = None
        if stage == HYDRA_STAGE:
            head = addr('_reach_queue') + SCRATCH_OFFSET + 4
        pb.button_press('up')
        # #1659: the Hydra's guard is measured on the authored fight, without
        # the bar v2 layer (hb_force 0xFF: no Bloodtide, floor, Hydralings or
        # act refill). keep_open holds its heads open.
        bar_off = addr('_hb_force') if stage == HYDRA_STAGE else None
        for frame in range(frames):
            if bar_off is not None:
                pb.memory[bar_off] = 0xFF
            pb.memory[boss + 5] = 200            # hold the transition freeze
            put16(pb, boss + 3, bx)
            put16(pb, boss + 7, by)
            if head is None:
                put16(pb, PL + 9, bx + 8)
                put16(pb, PL + 11, by + 40)
            else:
                put16(pb, PL + 9, pb.memory[head])
                put16(pb, PL + 11, pb.memory[head + 1] + 24)
            # #1996: the Blood Hydra's camp ring answers this very hero, who
            # fires from one spot; this measures the guard, not camping.
            pb.memory[addr('_miniboss_lob_t')] = 0
            pb.memory[PL + 13] = 2               # FACE_N
            pb.memory[PL + 15] = 200
            pb.memory[PL + 2] = pb.memory[PL + 1]
            if atk:
                pb.memory[PL + 5] = atk
            if frame % 6 == 0:
                if will:
                    pb.memory[PL + WILL_OFFSET] = WILL_MAX
                    pb.memory[PL + LEVEL_OFFSET] = 1
                pb.button_press('a')
                presses += 1
            elif frame % 6 == 3:
                pb.button_release('a')
            pb.tick()
            alive = pb.memory[boss] == 2 and pb.memory[boss + 1] & 1
            cur = pb.memory[boss + 14] if alive else 0
            if cur < last:
                hits += 1
                drops.append(last - cur)
            last = cur
            if not alive or cur == 0:
                break
        return dict(stage=stage, cls=class_id, atk=atk or base_atk, will=will, top=top, hits=hits,
                    presses=presses, frames=frame + 1, killed=last == 0,
                    hp_left=last, max_drop=max(drops) if drops else 0,
                    mean_drop=round(sum(drops) / len(drops), 2) if drops else 0)
    finally:
        pb.stop(save=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--stages', default='0,1,3,4,5,6,7,8')
    ap.add_argument('--classes', default='0,1,2,3,4')
    ap.add_argument('--atk', default='0,15', help='0 = stage-state ATK')
    ap.add_argument('--will', action='store_true', help='full-Will MAX every press')
    args = ap.parse_args()
    stages = [int(s) for s in args.stages.split(',')]
    classes = [int(s) for s in args.classes.split(',')]
    atks = [int(s) for s in args.atk.split(',')]
    sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
    rows = []
    for stage in stages:
        for cls in classes:
            for atk in atks:
                r = measure(stage, cls, atk, will=args.will)
                rows.append(r)
                print(json.dumps(r), flush=True)
    out = ROOT / 'tmp' / f'boss-hits-{sha[:8]}-{args.stages.replace(",", "")}-{args.classes.replace(",", "")}.json'
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(dict(rom_sha256=sha, rows=rows), indent=1))
    print(f'wrote {out}')


if __name__ == '__main__':
    main()
