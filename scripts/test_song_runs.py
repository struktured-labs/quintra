"""Mutation checks for the cartridge's arpeggio guard."""
import json
import unittest

from song_expression import pack_expression
from check_song_runs import (REFERENCE, SONGS, check, check_counter,
                             check_counter_gaps, check_steady_attacks,
                             check_wave_shapes, read_pulses, read_rows)


class TestExpression(unittest.TestCase):
    def test_round_trip(self):
        motif = [0, 255, 128, 41]
        expr, fx = motif * 2 + [6], [0, 1, 2, 3, 3, 2, 1, 0, 2]
        groups, pairs = pack_expression(expr, fx, len(expr))
        self.assertEqual(len(groups), 8)
        self.assertEqual(pairs[-2:], [0, 0])
        for i, value in enumerate(expr):
            start = i // 4 * 2
            index, flags = pairs[start:start+2]
            self.assertEqual(groups[index*4 + i%4], value)
            self.assertEqual((flags >> (2*(i%4))) & 3, fx[i])

    def test_optional_tables(self):
        self.assertEqual(pack_expression([], [], 4), ([], []))
        self.assertEqual(pack_expression([], [1, 2], 2), ([], [0, 9, 0, 0]))
        self.assertEqual(pack_expression([1]*4, [], 4), ([1]*4, [0]*4))
        with self.assertRaises(ValueError):
            pack_expression([1], [2, 3], 2)

    def test_dictionary_limit(self):
        expr = [n for n in range(256) for _ in range(4)]
        self.assertEqual(pack_expression(expr, [], len(expr))[1][-4], 255)
        with self.assertRaises(ValueError):
            pack_expression(expr + [1, 2, 3, 4], [], len(expr)+4)


class TestRuns(unittest.TestCase):
    def test_attack_duty_bits(self):
        lead = [60] * 8
        for row in range(8):
            ref = {'steady_attacks': [row]}
            def check_flag(fx):
                _, pairs = pack_expression([1]*8, fx, 8)
                text = 'song_sample_fxs[6] = {' + ','.join(f'0x{b:02x}' for b in pairs) + '};'
                return list(check_steady_attacks(text, lead, ref))

            flags = [1] * 8
            flags[row] = 2  # retain pitch scoop and adjacent duty changes
            self.assertFalse(check_flag(flags))
            flags[row] |= 1
            self.assertTrue(check_flag(flags))

    def test_missing_attack(self):
        ref = {'steady_attacks': [0]}
        self.assertTrue(list(check_steady_attacks('', [60], ref)))
        self.assertTrue(list(check_steady_attacks('song_fxs[2] = {0x00,0x00};', [None], ref)))

    def test_missing_bass_shape(self):
        index = (SONGS / 'song_index.h').read_text()
        driver = (SONGS.parent / 'music_data.c').read_text()
        self.assertFalse(list(check_wave_shapes(index, driver)))
        truncated = driver.replace('#define MUSIC_WAVE_COUNT 8', '#define MUSIC_WAVE_COUNT 6')
        errors = list(check_wave_shapes(index, truncated))
        self.assertTrue(any('requests missing CH3 wave' in e for e in errors))

    def test_reviewed_counter_gaps(self):
        refs = json.loads(REFERENCE.read_text())
        for slug in ('frost_wyrm', 'shadow_reaper', 'void_lord'):
            ref = refs[slug]
            commands = bytearray(read_rows(SONGS / f'song_{slug}.c')[1::4])
            self.assertTrue(ref['counter_gaps'], slug)
            self.assertFalse(list(check_counter_gaps(commands, ref)), slug)
            for row, expected in ref['counter_gaps']:
                self.assertIn(expected, (0, 1))
                for stray in (75 - 22, 1 - expected):
                    changed = commands.copy()
                    changed[row] = stray
                    self.assertTrue(list(check_counter_gaps(changed, ref)), (slug, row))

    def test_collapse_and_transpose(self):
        for slug, ref in json.loads(REFERENCE.read_text()).items():
            lead, counter = read_pulses(SONGS / f'song_{slug}.c')
            self.assertFalse(list(check(lead, ref)), slug)
            self.assertFalse(list(check_counter(counter, ref)), slug)
            for row, note in ref.get('counter', []):
                muted = counter.copy()
                muted[row] = None
                self.assertTrue(list(check_counter(muted, ref)), (slug, row, note))
            self.assertTrue(ref['moving'], slug)
            for row in ref['moving']:
                muted = lead.copy()
                muted[row:row + 16] = [72] * 16
                self.assertTrue(list(check(muted, ref)), (slug, row))
            for row, notes in ref['phrases']:
                wrong = lead.copy()
                wrong[row] = notes[0] + 1
                self.assertTrue(list(check(wrong, ref)), (slug, row))


if __name__ == '__main__':
    unittest.main()
