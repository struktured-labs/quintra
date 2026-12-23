"""Mutation checks for the cartridge's arpeggio guard."""
import json
import unittest

from song_expression import pack_expression
from check_song_runs import (REFERENCE, SONGS, check, check_counter,
                             check_counter_gaps, read_pulses, read_rows)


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
