#!/usr/bin/env python3
"""Fresh encounter: the snake eats, grows, spends length on an attack and eats
it back, over two real attack cycles (#1726; it used to grow once)."""
import hashlib
import json
import os
import re
from pathlib import Path
from make_stage_states import (boot_to_stage, advance_to_sanctuary, advance_to_boss,
                               symbol_addresses, select_rom_topology, put16)

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get('QUINTRA_TEST_ROM', ROOT / 'rom/working/quintra.gbc'))


def main():
    sha = hashlib.sha256(ROM.read_bytes()).hexdigest()
    a = symbol_addresses(ROM)
    noi = ROM.with_suffix('.noi').read_text()
    for name in ('_serpent_tail_visible', '_serpent_tail_x', '_serpent_tail_y',
                 '_loop_frame_counter'):
        a[name] = int(re.search(rf'DEF {name} 0x([0-9A-Fa-f]+)', noi)[1], 16)
    select_rom_topology(ROM)
    pb, _, _ = boot_to_stage(ROM, a, 1, 'normal', 0)
    trace = []
    out = ROOT / 'builds' / f'serpent-unwind-{sha[:8]}'
    out.mkdir(parents=True, exist_ok=True)
    try:
        advance_to_sanctuary(pb, a, 1)
        advance_to_boss(pb, a, 1)
        en, pl = a['_entities'], a['_player']
        boss = next(en+i*28 for i in range(32) if pb.memory[en+i*28] == 2
                    and pb.memory[en+i*28+1]&1 and pb.memory[en+i*28+20]&1)
        put16(pb, pl+9, 196)
        put16(pb, pl+11, 104)
        longest, shortest, regrown = 0, 48, False
        cycles = 0
        previous_state = 0
        unwinding_positions = set()
        # #1603: the budget is the game's own frames, not emulator ticks. This
        # fight already drops ~38% of ticks as lag frames, so any CPU cost
        # elsewhere (a music driver, an effect) stretched the second cycle
        # past a 4200-tick budget it cleared by 19 ticks, with the Serpent
        # identical per game frame (cycle 2 at game frame 3425 vs 3427).
        GAME_FRAMES = 3800                      # cycle 2 ends at ~3425
        game_frames = 0
        clock = pb.memory[a['_loop_frame_counter']]
        for frame in range(9000):               # backstop only
            if game_frames >= GAME_FRAMES:
                break
            pb.memory[pl+2] = pb.memory[pl+1]
            pb.tick()
            if pb.memory[a['_loop_frame_counter']] != clock:
                clock = pb.memory[a['_loop_frame_counter']]
                game_frames += 1
            length = pb.memory[a['_serpent_tail_visible']]
            state = pb.memory[boss+15]
            x, y = pb.memory[boss+3], pb.memory[boss+7]
            trace.append([frame, state, length, x, y, pb.memory[boss+21], pb.memory[boss+11]])
            # A burst's stretched tip may give back up to six segments; an
            # attack spends the tail to 33 at the least, and no closer than
            # 16 segments behind a ripe bud (which ripens as it pants, #1726).
            if longest == 48:
                shortest = min(shortest, length)
                regrown = regrown or (shortest <= 44 and length == 48)
            else:
                assert length >= longest - 6, (frame, 'earned tail shrank', longest, length)
            longest = max(longest, length)
            if previous_state == 2 and state == 1:
                cycles += 1
                pb.screen.image.save(str(out / f'cycle-{cycles}.png'))
            if state == 2:
                unwinding_positions.add((x, y))
            previous_state = state
            assert pb.memory[a['_loop_current_screen']] == 5
            if cycles >= 2:
                break
        assert longest == 48, ('never grew full body', longest)
        assert 30 <= shortest <= 44, ('an attack did not spend the tail', shortest)
        assert regrown, 'it never ate its length back'
        assert cycles >= 2, ('did not complete two unwind cycles', cycles, 'game frames', game_frames)
        assert len(unwinding_positions) >= 250, ('stationary recovery', len(unwinding_positions))
        print(f'[serpent-unwind] PASS length={longest}, cycles={cycles}, '
              f'unwind_positions={len(unwinding_positions)}, frames={len(trace)}, '
              f'game_frames={game_frames}')
    finally:
        pb.stop(save=False)
        (out / 'capture.json').write_text(json.dumps(dict(rom_sha256=sha,
            script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            fixture='Fresh boss entry; stationary player with HP replenished; no boss state injection.',
            trace=trace)))


if __name__ == '__main__':
    main()
