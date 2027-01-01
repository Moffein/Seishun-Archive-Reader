"""Regression tests for reward text, independent of game assets."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
import fan_items


def record(key, name='chocolate', description='a gift'):
    def languages(value):
        return dict(ja='ja-' + value, ko='ko-' + value, en='translation')
    return dict(id=key, names=languages(name), descriptions=languages(description))


class Items(unittest.TestCase):
    def check_rows(self, *records):
        original = fan_items.index([record(1)], 'en')
        current = fan_items.index(records)
        menus = dict(names={1: 'N'}, descriptions={1: 'D'})
        report = {}
        with patch.object(fan_items, 'index', return_value=current), \
                patch.object(fan_items, 'rows', return_value=[]), \
                patch.object(fan_items, 'references', return_value=(original, original)):
            result = fan_items.verify(None, {}, menus, False, report, {1, 2})
        self.assertEqual(menus, dict(names={1: 'N'}, descriptions={1: 'D'}))
        return result, report

    def test_move(self):
        result, report = self.check_rows(record(2))
        self.assertEqual(result, dict(names={2: 'N'}, descriptions={2: 'D'}))
        self.assertEqual(report['movedItems']['names'], {1: 2})

    def test_partial_fallback(self):
        result, report = self.check_rows(record(1, description='changed'))
        self.assertEqual(result, dict(names={1: 'N'}, descriptions={}))
        self.assertEqual(report['excludedItems'], dict(descriptions=[1]))

    def test_duplicate_and_non_reward(self):
        result, _ = self.check_rows(record(2), record(3))
        self.assertFalse(any(result.values()))
        result, _ = self.check_rows(record(3))
        self.assertFalse(any(result.values()))


if __name__ == '__main__':
    unittest.main()
