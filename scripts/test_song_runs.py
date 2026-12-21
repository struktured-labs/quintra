"""Mutation checks for the cartridge's arpeggio guard."""
import json
import unittest

from check_song_runs import REFERENCE, SONGS, check, check_counter, read_pulses


class TestRuns(unittest.TestCase):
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
