"""Compare both HP states of the whole Last Testament score with the render ROM.

Run after make music-render. Check the coda's bank transition, every row,
the tempo knots and the first full beat after wrapping.
"""
from pathlib import Path
import re
from pyboy import PyBoy
import song_pack
from quintra_song_index import song_header

ROOT = Path(__file__).resolve().parents[1]
ROM = ROOT / 'rom/music-render/quintra.gbc'
SONGS = ROOT / 'src/audio/songs'


def table(text, name):
    body = text.split(name + '[', 1)[1].split('{', 1)[1].split('}', 1)[0]
    return [int(v.strip(), 0) for v in body.split(',') if v.strip()]


def run(low):
    symbols = {k: int(v, 16) for k, v in re.findall(
        r'DEF (\S+) 0x([0-9A-Fa-f]+)', ROM.with_suffix('.noi').read_text())}
    score = (SONGS / 'song_hexa_dragmar.c').read_text()
    tail = (SONGS / 'hexa_coda.inc').read_text()
    rows = list(song_pack.unpack(song_pack.table(score)))
    assert len(rows) == 4 * int(re.search(r'HEXA_CODA_ROW (\d+)', tail)[1])
    rows += table(tail, 'hexa_coda')
    tempo = table(tail, 'hexa_tempo')
    pickup = int(re.search(r'HEXA_PICKUP_Q12 (\d+)', tail)[1])
    n = song_header(25)['rows']
    assert len(rows) == 4*n and len(tempo) == (n+7)//8
    pb = PyBoy(str(ROM), window='null', cgb=True, sound_emulated=False)
    pb.set_emulation_speed(0)
    m = pb.memory

    def word(key):
        addr = symbols[key]
        return m[addr] + 256*m[addr+1]

    try:
        pb.tick(120, False)
        m[symbols['_player']+2] = 4 if low else 20
        m[symbols['_render_track']] = 0x47
        m[symbols['_render_request']] = 1
        # Observe the completed row at a consistent point in the next tick.
        # A PyBoy frame boundary can land halfway through the banked reads
        # on bar changes, before the row cursor has been advanced.
        frames = []
        def sample(_):
            addr = symbols['_music_song_cur']
            frames.append((word('_music_song_row'), list(m[addr:addr+4]),
                           word('_music_song_row_q12')))
        fn = symbols['_music_song_frame']
        pb.hook_register(fn >> 16, fn & 65535, sample, None)
        played = elapsed = ticks = 0
        for frame in range(n*8):
            pb.tick(1, False)
            for cursor, data, actual_step in frames:
                # A late first tick can share a video frame with the second.
                assert abs(ticks - frame) <= 1, (low, ticks, frame)
                ticks += 1
                if ticks == 1:
                    assert cursor == 0
                    continue
                i = played % n
                if cursor != (i+1) % n:
                    continue
                assert data == rows[4*i:4*i+4], (low, i)
                step = pickup if not i else tempo[i//8]
                assert actual_step == step, (low, i, step)
                assert abs((ticks-2)*4096-elapsed) <= 2048, (low, i, frame)
                # #1827 adds the heartbeat at low HP without moving the tempo.
                assert bool(m[symbols['_music_layers']] & 0x80) == low, (low, i)
                elapsed += step
                played += 1
                if played == n+4:
                    return
            frames.clear()
        raise AssertionError(f'stalled at {played} of {n} rows')
    finally:
        pb.stop(save=False)


if __name__ == '__main__':
    run(False)
    run(True)
    print('Hexa score passed at both HP levels including the coda and loop.')
