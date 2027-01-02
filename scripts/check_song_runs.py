"""Protect reviewed rapid passages and flag new sustained substitutions.

Runs after song generation and on every ROM link without external audio files.
Check pulse onsets and the rests or holds between them. Validate the mix separately with
the Suno skill's scan_runs.py against same-tempo current and previous audio.
"""
import json
import re
from pathlib import Path

import song_pack

ROOT = Path(__file__).resolve().parents[1]
SONGS = ROOT / 'src/audio/songs'
REFERENCE = Path(__file__).with_name('song_runs.json')


def pitch(code):
    value = code & 127
    if 70 <= value <= 125:
        value -= 56
    return value + 22 if value > 1 else None


def read_rows(path):
    data = song_pack.unpack(song_pack.table(path.read_text()))
    if path.stem == 'song_hexa_dragmar':
        coda = path.with_name('hexa_coda.inc').read_text()
        tail = coda.split('hexa_coda[', 1)[1].split('};', 1)[0]
        data += bytes(int(x, 16) for x in re.findall(r'0x([0-9a-fA-F]{2})', tail))
    if not data or len(data) % 4:
        raise ValueError(f'Invalid song rows in {path}')
    return data


def read_pulses(path):
    data = read_rows(path)
    return list(map(pitch, data[::4])), list(map(pitch, data[1::4]))


def read_lead(path):
    return read_pulses(path)[0]


def check_counter(counter, ref):
    for row, note in ref.get('counter', []):
        if row >= len(counter) or counter[row] != note:
            yield f'row {row} lost the second pulse onset at MIDI {note}'


def check_counter_gaps(commands, ref):
    # A rest must cut the previous note. A hold keeps the underlying harmony
    # sounding without triggering a second melody in the lead's short gaps.
    for row, command in ref.get('counter_gaps', []):
        if row >= len(commands) or commands[row] != command:
            expected = 'hold' if command else 'rest'
            yield f'row {row} expected a second pulse {expected}'


def check(lead, ref):
    for start, notes in ref['phrases']:
        for i, expected in enumerate(notes):
            row = start + 2 * i
            if row >= len(lead) or lead[row] != expected:
                yield f'row {row} lost a reviewed onset at MIDI {expected}'
                break
    for row in ref['moving']:
        # Permit revoicing but never turn a rapid figure into a hold.
        window = [p for p in lead[row:row + 16] if p is not None]
        if len(window) < 4 or len(set(window)) < 2:
            yield f'row {row} lost rapid lead motion'


def check_steady_attacks(expression, lead, ref):
    """Each four-row group has an index and a byte with two FX bits per row."""
    if not ref.get('steady_attacks'):
        return
    if '_fxs[' not in expression:
        yield 'missing expression FX table'
        return
    data = expression.split('_fxs[', 1)[1].split('};', 1)[0]
    pairs = bytes(int(v, 16) for v in re.findall(r'0x([0-9a-fA-F]{2})', data))
    for row in ref['steady_attacks']:
        index = row // 4 * 2 + 1
        if row < 0 or row >= len(lead) or index >= len(pairs) or lead[row] is None:
            yield f'row {row} missing reviewed lead attack or FX byte'
        elif pairs[index] & (1 << (2 * (row % 4))):
            yield f'row {row} restored the narrow pulse start on a reviewed lead attack'


def check_wave_shapes(index, driver):
    """A missing shape silently falls back to the full-scale triangle on CH3."""
    count = int(re.search(r'#define\s+MUSIC_WAVE_COUNT\s+(\d+)', driver).group(1))
    table = driver.split('wave_shape[MUSIC_WAVE_COUNT][16]', 1)[1].split('};', 1)[0]
    waves = re.findall(r'\{([^{}]*)\}', table)
    if len(waves) != count or any(len(re.findall(r'0x[0-9A-Fa-f]{2}', w)) != 16 for w in waves):
        yield 'wave_shape must define a full 16-byte waveform for each instrument'
    entries = dict(re.findall(r'static const music_song_t song_(\w+)\s*=\s*\{([^}]+)\}', index))
    for slug in re.findall(r'&song_(\w+)', index):
        if slug not in entries:
            yield f'{slug} has no readable song header'
            continue
        shape = int(entries[slug].split(',')[10], 0)  # music_song_t.wave_shape
        if not 0 <= shape < count:
            yield f'{slug} requests missing CH3 wave {shape} (driver has {count})'


def main():
    refs = json.loads(REFERENCE.read_text())
    failures = list(check_wave_shapes((SONGS / 'song_index.h').read_text(),
                                      (SONGS.parent / 'music_data.c').read_text()))
    for slug, ref in refs.items():
        path = SONGS / f'song_{slug}.c'
        lead, counter = read_pulses(path)
        expression = (SONGS / f'expression_{slug}.c').read_text()
        failures.extend(f'{slug} {issue}' for issue in check_steady_attacks(expression, lead, ref))
        if ref.get('counter_gaps'):
            failures.extend(f'{slug} {issue}' for issue in check_counter_gaps(read_rows(path)[1::4], ref))
        failures.extend(f'{slug} {issue}' for issue in check_counter(counter, ref))
        failures.extend(f'{slug} {issue}' for issue in check(lead, ref))
    if failures:
        raise SystemExit('\n'.join(failures))
    print(f'[song-runs] OK {len(refs)} songs, '
          f'{sum(len(r["phrases"]) for r in refs.values())} reviewed phrases, '
          f'{sum(len(r.get("steady_attacks", [])) for r in refs.values())} steady attacks, '
          f'{sum(len(r["moving"]) for r in refs.values())} rapid windows, '
          f'{sum(len(r.get("counter", [])) for r in refs.values())} second pulse notes, '
          f'{sum(len(r.get("counter_gaps", [])) for r in refs.values())} reviewed rests/holds')


if __name__ == '__main__':
    main()
