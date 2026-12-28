#!/usr/bin/env python3
"""Native projected-body cleanup after lethal collision and menu redraw."""
import hashlib
import json
import re
from pathlib import Path
from quintra_harkstone import keep_open as keep_core_open
from quintra_vram import vram
from test_boss_identity import (
    ROM, ROOT, EN, PL, RS, TM, addr, enter_boss, projection_cells, put16)
from quintra_briar import keep_open as briar_keep_open


# #1306: the huge Hydra's heads (x, y, state, timer each) in borrowed scratch.
HYDRA_HEADS = addr('_reach_queue') + int(re.search(
    r"SCRATCH_GOLEM\s+\(\(u8 \*\)reach_queue \+ (\d+)\)",
    (ROOT / 'src/game/spawn_reach.h').read_text()).group(1))


# Harkstone (#1445): its wreck stands on pool ids 40..54, 9..20 and 55..57
# for the rest of the visit, so its own footprint is not a projection.
HK_WELL = addr('_hk_well')
HK_WELLS = [(2, 5), (11, 3), (21, 8)]


def wreck_cells(pb):
    w = pb.memory[HK_WELL]
    if w >= len(HK_WELLS):
        return 0
    tx, ty = HK_WELLS[w]
    return sum(55 <= vram(pb, 0, 0x9800 + y * 32 + x) <= 63
               for y in range(ty, ty + 6) for x in range(tx, tx + 6))


def projection_count(pb, stage=None):
    return projection_cells(pb) - (wreck_cells(pb) if stage == 0 else 0)


def main():
    sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
    script_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    out = ROOT / 'builds' / f'boss-defeat-{sha[:8]}-{script_sha[:8]}'
    out.mkdir(parents=True, exist_ok=True)
    report = dict(rom_sha256=sha, script_sha256=script_sha, records=[])
    screen = addr('_loop_current_screen')
    try:
        for stage in range(9):
            pb, boss = enter_boss(stage, keep_open=True)
            briar_keep_open(pb, stage)     # #1467: Briar Crown's crown
            r = dict(stage=stage, trace=[])
            report['records'].append(r)
            try:
                r['initial_projection_cells'] = projection_count(pb)
                if stage == 4:
                    # Bogheart's body is BG and uses no OBJ (#1575). Its live
                    # veins and sap bladders sit on map ids 55..63 (the
                    # hardware map only: the logical arena stays floor), and
                    # the defeat below must clear every one. Its bark is shut
                    # but for the valve's slack: hold it open.
                    logical = sum(55 <= v <= 63 for v in pb.memory[TM:TM + 20 * 17])
                    assert logical == 0, 'Bogheart veins wrote the logical map'
                    assert r['initial_projection_cells'] > 0, 'Bogheart has no veins'
                    assert pb.memory[addr('_bog_dead')] == 0, 'Bogheart not standing'
                    keep_core_open(pb, 4)
                elif stage == 0:
                    # Harkstone's stone is BG and uses no OBJ (#1445).
                    assert r['initial_projection_cells'] == 0, 'Harkstone still has a detached mural'
                    assert pb.memory[HK_WELL] < 3, 'Harkstone stone not standing'
                    keep_core_open(pb)       # its shut stone eats shots
                elif stage == 3:
                    # The Frost Wyrm's body is BG and uses no OBJ (#1505):
                    # the Spider's 24-OBJ body is gone. Its head is shut
                    # but for its punish windows, so hold it open.
                    assert r['initial_projection_cells'] == 0, 'Frost Wyrm still has a detached mural'
                    assert pb.memory[addr('_wy_dead')] == 0, 'Frost Wyrm not standing'
                    keep_core_open(pb, 3)
                elif stage in (5, 6, 7, 8):
                    assert r['initial_projection_cells'] == 0, 'Moving boss still has a detached mural'
                    if stage == 7:
                        keep_core_open(pb, 7)   # #1659: the Hydra's idle heads are shut
                    r['entry_oam_trace'] = []
                    stable = 0
                    for frame in range(60):
                        large = stage in (4,7)
                        # #1306: the huge Golem's body is BG; its two
                        # fists are the 8 OBJ at tiles 40..47.
                        # The tall Duskharrow is 20 bank-1 OBJ (4x5); the
                        # huge Hydra's heads and 3-segment necks are 21, on
                        # the 28 tiles from 40 (#1909: a look for each head).
                        tile_count = (21 if stage == 7 else 24 if large
                                      else 8 if stage == 6
                                      else 20 if stage == 5 else 16)
                        # #1883: he skips 2 to 4 (nearly) blank cells, by the pose.
                        shown = (16, 17, 18) if stage == 5 else (tile_count,)
                        bank1 = large or stage == 5
                        tiles = 28 if stage == 7 else tile_count
                        count = sum(40 <= pb.memory[0xFE02+i*4] < 40+tiles
                                    and pb.memory[0xFE00+i*4] != 0
                                    and bool(pb.memory[0xFE03+i*4]&8) == bank1 for i in range(40))
                        r['entry_oam_trace'].append([frame,count,pb.memory[boss+24]])
                        stable = stable+1 if count in shown else 0
                        if stable >= 3:
                            break
                        pb.memory[PL+2] = pb.memory[PL+1]
                        pb.tick()
                    else:
                        raise AssertionError((stage,'no complete moving body before defeat'))
                elif stage == 2:
                    assert r['initial_projection_cells'] == 0, 'Kilnback still has a detached mural'
                else:
                    assert r['initial_projection_cells'] > 0, (stage, 'missing live body')
                pb.screen.image.save(str(out / f'{stage}-before.png'))
                before = list(pb.memory[TM:TM+340])
                r['initial_targetable'] = bool(pb.memory[boss+1]&4)
                r['lethal_fixture'] = 'one HP, final generic phase, frozen exposed collision anchor'
                pb.memory[boss+14] = 1
                pb.memory[boss+2] = 4 if stage in (7, 8) else 3  # four-act finales (#318)
                pb.memory[boss+5] = 240
                pb.tick(4)
                for _ in range(26):
                    if stage not in (3, 4) or pb.memory[boss+14] != 1:
                        break
                    pb.tick()
                # The Frost Wyrm (#1505) and Bogheart (#1575) regain phase HP
                # as the act jumps to IV in that settle: put the one HP back.
                pb.memory[boss+14] = 1
                if stage == 8:
                    pb.memory[addr('_rf_state')] = 0   # no Refusal's ring (#1910)
                r['settled_anchor'] = list(pb.memory[boss:boss+28])
                pb.memory[boss+1] |= 4
                pb.memory[boss+25] = 0xEE
                for i in range(32):
                    e = EN+i*28
                    if e != boss:
                        for j in range(28):
                            pb.memory[e+j] = 0
                shot = EN if EN != boss else EN+28
                pb.memory[shot] = 1
                pb.memory[shot+1] = 0x17
                if stage == 7:
                    # #1306: only a living head takes the huge Hydra's
                    # hits; the middle one never withers.
                    put16(pb, shot+3, pb.memory[HYDRA_HEADS+4]+4)
                    put16(pb, shot+7, pb.memory[HYDRA_HEADS+5]+4)
                else:
                    put16(pb, shot+3, pb.memory[boss+3])
                    put16(pb, shot+7, pb.memory[boss+7])
                pb.memory[shot+14] = 1
                pb.memory[shot+16] = 120
                pb.memory[shot+25] = 0xEE
                pb.memory[shot+26] = 10
                put16(pb, PL+9, 32)
                put16(pb, PL+11, 112)
                for frame in range(120):
                    pb.tick()
                    count = projection_count(pb, stage) if pb.memory[screen] == 5 else -1
                    map_count = sum(55 <= v <= 63 for v in pb.memory[TM:TM+340])
                    r['trace'].append([frame,pb.memory[RS+11],pb.memory[screen],count,map_count])
                    if pb.memory[RS+11] == stage+1 and count == 0 and map_count == 0:
                        break
                else:
                    raise AssertionError((stage, 'body survived defeat', r['trace'][-1]))
                for y in range(1,16):
                    for x in range(1,19):
                        old = before[y*20+x]
                        if not 55 <= old <= 63:
                            assert pb.memory[TM+y*20+x] == old, (stage,x,y,'unrelated terrain changed')
                r['cleanup_frame'] = frame
                if stage < 8:
                    pb.tick(20)
                    if stage in (3,4,7):
                        assert not any(pb.memory[0xFE00+i*4] and pb.memory[0xFE03+i*4]&8
                                       for i in range(40)), 'large boss survived death in OAM'
                    assert projection_count(pb, stage) == 0
                    pb.screen.image.save(str(out / f'{stage}-after.png'))
                    r['menu_trace'] = []
                    pb.button_press('start')
                    for menu_frame in range(120):
                        pb.tick()
                        r['menu_trace'].append([menu_frame,pb.memory[screen]])
                        if pb.memory[screen] == 9:
                            break
                    pb.button_release('start')
                    assert pb.memory[screen] == 9
                    pb.tick(4)
                    pb.button_press('b')
                    for menu_frame in range(120):
                        pb.tick()
                        r['menu_trace'].append([120+menu_frame,pb.memory[screen]])
                        if pb.memory[screen] == 5:
                            break
                    pb.button_release('b')
                    pb.tick(4)
                    assert pb.memory[screen] == 5
                    assert projection_count(pb, stage) == 0, (stage, 'menu restored dead projection')
                    assert list(pb.memory[TM+9:TM+11]) == [3,3]
                    assert pb.memory[addr('_music_track_id')] == 19
                    pb.screen.image.save(str(out / f'{stage}-menu-resume.png'))
                else:
                    pb.screen.image.save(str(out / f'{stage}-cleanup-boundary.png'))
                r['passed'] = True
                print(f'[boss-defeat-art] {stage+1}/9 body clears by frame {frame}',flush=True)
            finally:
                pb.stop(save=False)
        report['passed'] = True
    finally:
        (out / 'capture.json').write_text(json.dumps(report))


if __name__ == '__main__':
    main()
