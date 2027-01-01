"""Shared matching invariants. Run with python -B tests/fan_matching.py."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
from fan_translations import matching


class Evidence(unittest.TestCase):
    def test_ignore_translation_column_and_blanks(self):
        values = matching.fingerprints({'ja': 'J', 'en': 'edited', 'ko': '  '}, 'en')
        self.assertEqual(set(values), {'ja'})

    def test_exact_agreement_is_language_specific(self):
        self.assertFalse(matching.agrees({'ja': 'x'}, {'en': 'x'}))
        self.assertFalse(matching.agrees({'ja': 'x'}, {'ja': 'x'}, minimum=2))

    def test_zero_is_a_valid_position_and_repeats_are_ambiguous(self):
        owners = matching.unique_owners([('a', 0), ('b', 1), ('b', 2), ('b', 3)])
        self.assertEqual(owners, {'a': 0, 'b': None})
        self.assertEqual(matching.consensus([0, 0]), 0)

    def test_conflicting_language_overrides_majority(self):
        self.assertIsNone(matching.consensus([1, 1, 2]))
        self.assertIsNone(matching.consensus([1]))
        self.assertEqual(matching.consensus([1], minimum=1), 1)

    def test_duplicate_on_either_side_cannot_vote(self):
        before = {'a': 1, 'b': None, 'c': 1}
        after = {'a': 0, 'b': 0, 'c': None}
        self.assertIsNone(matching.moved_destination(1, before, before, after))
        after['c'] = 0
        self.assertEqual(matching.moved_destination(1, before, before, after), 0)

    def test_reject_all_competing_claimants(self):
        moves = dict(matching.uncontested({1: [2, 3], 4: [0]}))
        self.assertEqual(moves, {0: 4})


if __name__ == '__main__':
    unittest.main()
