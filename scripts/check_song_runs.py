"""Protect reviewed rapid passages and flag new sustained substitutions.

Runs after song generation and on every ROM link without external audio files.
Check pulse onsets and the rests or holds between them. Validate the mix separately with
the Suno skill's scan_runs.py against same-tempo current and previous audio.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SONGS = ROOT / 'src/audio/songs'
REFERENCE = Path(__file__).with_name('song_runs.json')


def pitch(code):
    value = code & 127
    if 70 <= value <= 125:
        value -= 56
    return value + 22 if value > 1 else None


def read_rows(path):
    body = path.read_text().split('_rows[', 1)[1].split('};', 1)[0]
    data = bytes(int(x, 16) for x in re.findall(r'0x([0-9a-fA-F]{2})', body))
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


def main():
    refs = json.loads(REFERENCE.read_text())
    failures = []
    for slug, ref in refs.items():
        path = SONGS / f'song_{slug}.c'
        lead, counter = read_pulses(path)
        if ref.get('counter_gaps'):
            failures.extend(f'{slug} {issue}' for issue in check_counter_gaps(read_rows(path)[1::4], ref))
        failures.extend(f'{slug} {issue}' for issue in check_counter(counter, ref))
        failures.extend(f'{slug} {issue}' for issue in check(lead, ref))
    if failures:
        raise SystemExit('\n'.join(failures))
    print(f'[song-runs] OK {len(refs)} songs, '
          f'{sum(len(r["phrases"]) for r in refs.values())} reviewed phrases, '
          f'{sum(len(r["moving"]) for r in refs.values())} rapid windows, '
          f'{sum(len(r.get("counter", [])) for r in refs.values())} second pulse notes, '
          f'{sum(len(r.get("counter_gaps", [])) for r in refs.values())} reviewed rests/holds')


if __name__ == '__main__':
    main()
