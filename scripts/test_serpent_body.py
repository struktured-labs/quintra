#!/usr/bin/env python3
"""Native moving BG tail, projectile OAM separation and menu/defeat cleanup."""
import hashlib
import json
import os
import re
from pathlib import Path

from boss_touch_table import touch_cost
from test_boss_identity import authored_fight
from quintra_briar import keep_open  # noqa: E402
from quintra_vram import vram
from make_stage_states import (boot_to_stage, advance_to_sanctuary, advance_to_boss,
                               symbol_addresses, select_rom_topology, put16)

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get('QUINTRA_TEST_ROM', ROOT / 'rom/working/quintra.gbc'))


def body_attr(v):
    """A hedge cell's attr: palette 6 (a plate, or a bud from VRAM bank 1,
    0x0E) or a withered cell's dead twigs (floor palette, bank 1: 0x08)."""
    return v & 7 == 6 or v == 0x08


def attrs(pb):
    # Read bank 1 directly, never writing VBK (#1276, #1307). A frame can end
    # mid-upload with VBK=1; forcing it to 0 made the game's next attribute
    # write land in the tile map (palette 6 became tile 6, #572's trap).
    return vram(pb, 1, 0x9800, 0x9A20)


def bg_tile(pb, cell):
    return vram(pb, 0, 0x9800 + cell)


def main():
    sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
    a = symbol_addresses(ROM)
    noi = ROM.with_suffix('.noi').read_text()
    for name in ('_serpent_tail_visible', '_serpent_tail_x', '_serpent_tail_y',
                 '_entity_anim_counter', '_serpent_body_dirty', '_serpent_tail_active',
                 '_oam_cap_lines_off'):
        match = re.search(rf'DEF {name} 0x([0-9A-Fa-f]+)', noi)
        if match:
            a[name] = int(match[1], 16)
    script_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    out = ROOT / 'builds' / f'serpent-body-{sha[:8]}-{script_sha[:8]}'
    out.mkdir(parents=True, exist_ok=True)
    report = dict(rom_sha256=sha, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), trace=[])
    select_rom_topology(ROM)
    pb, _, _ = boot_to_stage(ROM, a, 1, 'normal', 0)
    try:
        advance_to_sanctuary(pb, a, 1)
        advance_to_boss(pb, a, 1)
        en, pl = a['_entities'], a['_player']
        boss = next(en+i*28 for i in range(32) if pb.memory[en+i*28] == 2
                    and pb.memory[en+i*28+1]&1 and pb.memory[en+i*28+20]&1)
        authored_fight(pb)   # body-edge probes check the authored 1 damage (#661)
        put16(pb, pl+9, 72)
        put16(pb, pl+11, 112)
        for frame in range(2200):
            pb.memory[pl+2] = pb.memory[pl+1]
            pb.tick()
            length = pb.memory[a['_serpent_tail_visible']]
            report['trace'].append([frame, length, pb.memory[boss+15],
                                    pb.memory[a['_entity_anim_counter']]])
            if length >= 48:
                break
        assert length == 48, ('body did not reach 48 segments', length)
        points = [(pb.memory[a['_serpent_tail_x']+i], pb.memory[a['_serpent_tail_y']+i])
                  for i in range(49)]
        gaps = [abs(x-u)+abs(y-v) for (x,y),(u,v) in zip(points, points[1:])]
        report['full_body_points'] = points
        assert all(8 <= gap <= 10 for gap in gaps), ('disconnected sampled body', gaps)
        assert sum(gaps) >= 384, ('shortened route', sum(gaps))
        cells = {i for i, v in enumerate(attrs(pb)) if body_attr(v)}
        report['full_body_cells'] = sorted(cells)
        assert len(cells) >= 38, ('full-grown body folded into an overlapping mass', len(cells))
        pb.screen.image.save(str(out / 'full-body.png'))
        tile_art = bytes(pb.memory[0, 0x9370:0x9400])   # bank 0, whatever VBK holds now
        palette_index = pb.memory[0xFF68]
        palette_bytes = []
        for index in range(48, 56):
            pb.memory[0xFF68] = index
            palette_bytes.append(pb.memory[0xFF69])
        pb.memory[0xFF68] = palette_index
        palette = [palette_bytes[i] | palette_bytes[i+1] << 8 for i in range(0, 8, 2)]
        report['body_palette'] = palette
        # Since #50 the coil shares Verdant Hollow's boss OBJ ramp with the
        # hood (serpent_body.c; test_serpent_jaw pins the hood side).
        assert palette == [0x0000, 0x1902, 0x2EE5, 0x235F], \
            f'coil left the Verdant boss ramp: {[hex(c) for c in palette]}'
        colors = [(tile_art[row] >> bit & 1) | ((tile_art[row+1] >> bit & 1) << 1)
                  for row in range(0, 144, 2) for bit in range(8)]
        report['body_pixel_counts'] = [colors.count(color) for color in range(4)]
        # #106 replaced the hand-drawn coil with GPT Image art, so the old
        # per-pixel heuristics (four lit scales, rounded corners) no longer
        # describe it. Pin the upload instead: VRAM holds body_art exactly.
        source = (ROOT / 'src/render/serpent_body.c').read_text()
        body = re.search(r'body_art\[144\] = \{([^}]*)\}', source)
        assert body, 'serpent_body.c lost body_art'
        expected_art = bytes(int(v, 16) for v in re.findall(r'0x[0-9a-fA-F]+', body.group(1)))
        assert len(expected_art) == 144
        assert tile_art == expected_art, 'VRAM body atlas differs from body_art'
        for button in ('start', 'b'):
            pb.button(button)
            pb.tick(90)
        assert pb.memory[a['_loop_current_screen']] == 5
        report['menu_before_settle'] = dict(
            dirty=pb.memory[a['_serpent_body_dirty']],
            cells=[i for i,v in enumerate(attrs(pb)) if body_attr(v)])
        # LCD ticks can stop between trail simulation and its VRAM upload.
        pb.memory[boss+5] = 240
        pb.tick(6)
        assert bytes(pb.memory[0x9370:0x9400]) == tile_art, 'menu lost body atlas'
        expected = set()
        for i in range(1, 49):
            tx = pb.memory[a['_serpent_tail_x']+i] >> 3
            ty = pb.memory[a['_serpent_tail_y']+i] >> 3
            expected.update(y*32+x for y in (ty,) for x in (tx,)
                            if 0 < x < 27 and 0 < y < 16)
        # #1467: a bud cell is the hedge palette from VRAM bank 1 (0x0E),
        # a withered cell is dead twigs on the floor palette (0x08).
        restored = {i for i, v in enumerate(attrs(pb)) if body_attr(v)}
        report['menu_body_cells'] = sorted(restored)
        assert restored == expected, ('menu lost moving body', sorted(expected-restored), sorted(restored-expected))

        pb.memory[boss+5] = 240
        pb.tick(6)
        settled = {i for i,v in enumerate(attrs(pb)) if body_attr(v)}
        report['contour_tiles'] = []
        cell_attrs = attrs(pb)
        for cell in sorted(settled):
            # #1467: bud and withered cells draw their own art from VRAM
            # bank 1 (test_briar_crown.py pins it); the plates are bank 0.
            if cell_attrs[cell] & 0x08:
                continue
            top, bottom = cell-32 not in settled, cell+32 not in settled
            left, right = cell-1 not in settled, cell+1 not in settled
            variant = (5 if left else 6 if right else 1) if top else (
                (7 if left else 8 if right else 2) if bottom else (3 if left else 4 if right else 0))
            actual = bg_tile(pb, cell)
            report['contour_tiles'].append([cell,actual,55+variant])
            assert actual == 55+variant, ('stale or wrong contour',cell,actual,55+variant)
        pb.screen.image.save(str(out / 'contour-settled.png'))

        # Isolate twelve native boss shots from encounter FX and old volleys.
        report['player_before_projectile_fixture'] = list(pb.memory[pl:pl+24])
        put16(pb, pl+9, 192)
        put16(pb, pl+11, 112)
        pb.memory[boss+5] = 240
        put16(pb, boss+3, 32)
        put16(pb, boss+7, 32)
        for slot in range(32):
            e = en+slot*28
            if e != boss:
                for byte in range(28):
                    pb.memory[e+byte] = 0
        slots = [en+i*28 for i in range(32) if en+i*28 != boss][:12]
        for i, e in enumerate(slots):
            pb.memory[e] = 1
            pb.memory[e+1] = 0x87
            put16(pb, e+3, 40+(i%4)*24)
            put16(pb, e+7, 40+(i//4)*24)
            pb.memory[e+12] = 208
            pb.memory[e+13] = 4
            pb.memory[e+14] = 1
            pb.memory[e+16] = 150
            pb.memory[e+17] = 0
            pb.memory[e+18] = 2
            pb.memory[e+23] = 0xD0
            pb.memory[e+25] = 0x44
        # Twelve shots on three lines: this checks that each gets a slot.
        # The per-line cap would flicker some of them off a crowded line,
        # so it is off here (#1145; test_oam_line_cap*.py cover it).
        pb.memory[a['_oam_cap_lines_off']] = 1
        pb.tick(4)
        oam = [list(pb.memory[0xFE00+i*4:0xFE04+i*4]) for i in range(40)]
        report['oam'] = oam
        # The head keeps OAM 4..15 in either picture: closed (sprite tiles
        # 40..51) or the open jaw (bank-1 128..139, state 1 / storm charge).
        # Which one shows after four frames depends on loop speed (#931).
        head = [oam[i][2] for i in range(4, 16)]
        report['head_tiles'] = head
        assert (all(40 <= t <= 51 for t in head)
                or head == list(range(128, 140))), ('head OAM overwritten', head)
        assert sum(208 <= row[2] <= 223 and row[0] != 0 for row in oam[16:]) == 12, 'shots lost to body'
        assert not any(52 <= row[2] <= 53 and row[0] for row in oam), 'tail still consumes OAM'
        pb.screen.image.save(str(out / 'body-and-twelve-shots.png'))

        report['collision_probes'] = []
        # Each probe places the hero as a pass begins (input_poll, bank 0).
        # A pass with Briar moving runs past the VBlank line a PyBoy tick
        # stops at, so a write between ticks lands mid-pass and the pass
        # writes back the x it read: on #2019's CI cart (#2032 on main) the
        # hero put at 83 came back at 190 and never reached the hedge.
        poll = int(re.search(r'DEF _input_poll 0x([0-9A-Fa-f]+)',
                             ROM.with_suffix('.noi').read_text()).group(1), 16)
        placing = []

        def place_hero(_):
            if not placing:
                return
            x, y = placing.pop()
            put16(pb, pl+9, x)
            put16(pb, pl+11, y)
            pb.memory[pl+2] = 10
            pb.memory[pl+15] = pb.memory[pl+20] = 0

        pb.hook_register(poll >> 16, poll & 0xFFFF, place_hero, None)
        for offset in (7, 8):
            for e in slots:
                pb.memory[e] = pb.memory[e+1] = 0
            put16(pb, boss+3, 128)
            put16(pb, boss+7, 24)
            pb.memory[boss+5] = 0
            pb.memory[boss+15] = 1
            pb.memory[boss+10] = 96
            pb.memory[boss+18] = 200
            pb.memory[a['_serpent_tail_x']] = 140
            pb.memory[a['_serpent_tail_y']] = 36
            for i in range(1, 49):
                pb.memory[a['_serpent_tail_x']+i] = 80
                pb.memory[a['_serpent_tail_y']+i] = 64
            pb.memory[a['_serpent_body_dirty']] = 1
            # A pass may be under way, and the last probe's hit throws the
            # hero: let both end on i-frames, then place them.
            pb.memory[pl+15] = 60
            pb.tick(2)
            for i in range(32):          # a snakelet can have hatched here
                e = a['_entities']+i*28
                if e != boss and pb.memory[e] == 2:
                    pb.memory[e] = pb.memory[e+1] = 0
            # #1828: only a hero who walks into the hedge pays. A player holds the
            # pad before they reach it: pressed a pass early, so that the hedge's
            # first look at the pad does not depend on where in the frame the
            # hero was put (#1997 moved it by shortening boss_touch.c).
            if offset == 7:
                pb.button_press("left")
                pb.tick(1)
            placing.append((84+offset-8, 68-12))
            for _ in range(8):
                pb.tick(1)
                if not placing:
                    break
            assert not placing, 'no pass began to place the hero'
            pb.tick(3)
            pb.button_release("left")
            hp = pb.memory[pl+2]
            report['collision_probes'].append([offset, hp])
            assert hp == (10 - touch_cost(1) if offset == 7 else 10), ('body-edge collision', offset, hp)

        # Resolve a real lethal collision, including reward-slot reuse.
        # Briar Crown's crown is shut unless it blooms (#1467): hold it open.
        keep_open(pb)
        pb.memory[boss+14] = 1
        pb.memory[boss+5] = 40
        shot = slots[0]
        for byte in range(28):
            pb.memory[shot+byte] = 0
        pb.memory[shot] = 1
        pb.memory[shot+1] = 0x17
        put16(pb, shot+3, pb.memory[boss+3])
        put16(pb, shot+7, pb.memory[boss+7])
        pb.memory[shot+14] = 1
        pb.memory[shot+16] = 40
        pb.memory[shot+25] = 0xDD
        pb.memory[shot+26] = 10
        report['defeat_frames'] = []
        for frame in range(32):
            pb.tick()
            active = pb.memory[a['_serpent_tail_active']]
            report['defeat_frames'].append([frame, pb.memory[boss], active])
            # briar_fall (#1467) drops the renderer just before the kill
            # retires the body; a frame can end between the two (#760).
            if not active and pb.memory[boss] != 2:
                break
        assert pb.memory[boss] != 2, 'lethal collision did not retire boss'
        assert pb.memory[a['_serpent_tail_active']] == 0, 'Serpent renderer retained reward slot'
        # #1467/#1443: no live hedge is left, but the body is not cleared to
        # floor: it lies where it fell as dead bramble (floor palette, VRAM
        # bank 1, tiles 9..11) under the wilted crown (tiles 40..50).
        pb.tick(4)
        cell_attrs = attrs(pb)
        assert not any(v & 7 == 6 for v in cell_attrs), 'live hedge remained after defeat'
        tiles = vram(pb, 0, 0x9800, 0x9A20)
        bramble = sum(1 for t, v in zip(tiles, cell_attrs) if v == 0x08 and 9 <= t <= 11)
        crown = sum(1 for t, v in zip(tiles, cell_attrs) if v == 0x08 and 40 <= t <= 50)
        report['wreck'] = dict(bramble=bramble, crown=crown)
        # The fixture above folds all 48 segments onto one cell (10, 8);
        # test_briar_acts checks a full-length wreck and its redraw.
        dead = 8 * 32 + 10
        assert cell_attrs[dead] == 0x08 and (9 <= tiles[dead] <= 11 or 40 <= tiles[dead] <= 50), (
            f'the dead hedge cell is {tiles[dead]}/{cell_attrs[dead]:#x}, not bramble')
        assert crown >= 8, f'the wilted crown is missing ({crown} tiles)'
        report['passed'] = True
        print(f'[serpent-body] PASS 48 segments, broad BG body, menu restore, 12 shots + head, '
              f'defeat leaves the wreck ({bramble} bramble cells, {crown} crown tiles)')
    finally:
        pb.stop(save=False)
        (out / 'capture.json').write_text(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
