"""Run with python tests/label_matching.py from the project root."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
from fan_translations.localized_fields import build, match


class LabelMatching(unittest.TestCase):
    def setUp(self):
        self.text = dict(ja='J', ko='K', en='E')
        self.source = build([(0xffffffff, self.text)], exclude='en')

    def resolve(self, rows):
        return match({-1: 'translated'}, self.source, build(rows), self.source)

    def test_stable_id(self):
        self.assertEqual(self.resolve([(-1, dict(ko='K'))]), ({-1: 'translated'}, {}, []))
        self.assertEqual(self.resolve([(-1, dict(en='E'))]), ({}, {}, [-1]))

    def test_moved_id(self):
        self.assertEqual(self.resolve([(9, self.text)]), ({9: 'translated'}, {-1: 9}, []))
        self.assertEqual(self.resolve([(9, dict(ko='K'))]), ({}, {}, [-1]))

    def test_ambiguous(self):
        self.assertEqual(self.resolve([(9, self.text), (10, self.text)]), ({}, {}, [-1]))
        self.source['2'] = self.source['-1']
        self.assertEqual(self.resolve([(9, self.text)]), ({}, {}, [-1]))

    def test_conflict(self):
        self.source = build([(-1, self.text)])
        rows = [(9, dict(ja='J', ko='K')), (10, dict(en='E'))]
        self.assertEqual(self.resolve(rows), ({}, {}, [-1]))

    def test_occupied(self):
        current = build([(9, self.text)])
        labels = {-1: 'old', 9: 'new'}
        self.assertEqual(match(labels, self.source, current, self.source), ({}, {}, [-1, 9]))


if __name__ == '__main__':
    unittest.main()
