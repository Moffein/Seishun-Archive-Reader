"""Synthetic cross-version matching tests. Run with python -B tests/scenario_matching.py."""
from pathlib import Path
import sys
import unittest
import hashlib
import json
import tempfile
from unittest.mock import Mock, patch
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
from fan_translations.files import write_json
import scenario_matching
from scenario_matching import INDEX, anchor, match, reconcile, row_key, save_index


def keys(*texts):
    return [row_key(i, 0, text) for i, text in enumerate(texts, 1)]


def localized(line, script, branch=0, **texts):
    return row_key(line, branch, script, {k: texts.get(k, '') for k in ('en', 'th', 'ja', 'zh-TW')})


class Matching(unittest.TestCase):
    def test_replaced_column_and_branch_excluded(self):
        for column in ('en', 'th', 'ja', 'zh-TW'):
            old = [localized(1, 'old', **{column: 'same'})]
            new = [localized(1, 'new', **{column: 'same'})]
            self.assertFalse(match(old, new, column))
        old = [localized(1, 'old', ja='A', en='Hello')]
        new = [localized(1, 'new', en='Hello')]
        self.assertEqual(match(old, new, 'th'), {1: (1, 'fallback:en')})
        self.assertFalse(match(old, [localized(1, 'new', 2, en='Hello')], 'th'))

    def test_movement_requires_agreement(self):
        old = [localized(1, 'old', th='T', ja='J')]
        self.assertFalse(match(old, [localized(2, 'new', th='T')], 'en'))
        new = [localized(2, 'new', th='T', ja='J')]
        self.assertEqual(match(old, new, 'en'), {1: (2, 'fallback:ja+th')})

    def test_conflicts_and_competing_claims(self):
        old = [localized(1, 'old', ja='A', th='B', **{'zh-TW': 'C'})]
        new = [localized(1, 'new', ja='A', th='B'), localized(2, 'other', **{'zh-TW': 'C'})]
        self.assertFalse(match(old, new, 'en'))
        old = [localized(1, 'one', ja='A'), localized(2, 'two', th='B', **{'zh-TW': 'C'})]
        new = [localized(1, 'new', ja='A', th='B', **{'zh-TW': 'C'})]
        self.assertFalse(match(old, new, 'en'))

    def test_duplicates_and_existing_matches(self):
        old = [localized(1, 'first', ja='A'), localized(2, 'second', ja='A')]
        self.assertFalse(match(old, [localized(1, 'new', ja='A')], 'en'))
        old = [localized(1, 'first', ja='A'), localized(2, 'second')]
        new = [localized(1, 'second', ja='A')]
        self.assertEqual(match(old, new, 'en'), {2: (1, 'moved')})
        self.assertFalse(match([[1, 'legacy', None]], new, 'en'))

    def test_moves_and_context(self):
        old = keys('start', 'yes', 'middle', 'yes', 'end')
        new = keys('inserted', 'start', 'yes', 'middle', 'yes', 'end')
        pairs = match(old, new)
        self.assertEqual(pairs[1], (2, 'moved'))
        self.assertEqual(pairs[4], (5, 'context'))
        self.assertEqual(len(set(j for j, _ in pairs.values())), 5)

    def test_ambiguous_repeat(self):
        old = keys('start', 'yes', 'yes', 'end')
        new = keys('start', 'yes', 'yes', 'yes', 'end')
        self.assertEqual(set(match(old, new)), {1, 4})
        self.assertFalse(match(keys('yes', 'yes'), keys('yes', 'yes', 'yes')))

    def test_caption_movement(self):
        old = keys('#zmc;instant;0,30;2528\n#st;[20,40];serial;60;hello')
        new = keys('#st;[-10,20];smooth;45;hello[wa:500] ')
        self.assertEqual(match(old, new), {1: (1, 'presentation')})
        self.assertFalse(match(old, keys('#st;[0,1];serial;40;goodbye')))

    def test_branch_speaker_and_blank(self):
        self.assertFalse(match(keys('yes'), [row_key(1, 7, 'yes')]))
        self.assertFalse(match(keys('1;A;00;yes'), keys('1;B;00;yes')))
        self.assertFalse(match(keys(''), keys('')))

    def test_sparse_translations_stay_in_group(self):
        source = {'101': keys('one', 'two'), '102': keys('two')}
        target = {101: keys('two', 'one')}
        groups = {101: {2: 'edited'}, 102: {1: 'unrelated'}}
        report = dict(matched=Counter(), unresolved={})
        reconcile(groups, source, target, report)
        self.assertEqual(groups, {101: {1: 'edited'}})
        self.assertEqual(report['unresolved'], {102: [1]})


class NativePacks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.refs = self.folder / 'Reference'
        self.refs.mkdir()

    def row(self, ko, ja='', en='', branch=0, group=42):
        row = Mock()
        row.int64.return_value = group
        row.int32.return_value = branch
        row.text.side_effect = {9: ko, 10: ja, 11: '', 12: '', 13: en}.__getitem__
        return row

    def bind(self, rows, lines):
        groups = {42: lines}
        report = dict(matched=Counter(), unresolved={})
        with patch.object(scenario_matching, 'rows', return_value=rows):
            path, saved, index = anchor(self.folder, groups, report=report)
        if index is not None:
            save_index(self.refs, index)
        write_json(path, saved)
        return groups.get(42, {}), report

    def test_original_positions_survive_repeated_updates(self):
        first = self.row('A', 'J', 'English')
        last = self.row('B', 'Other', 'Other')
        lines = {1: 'one', 3: 'two'}
        self.assertEqual(self.bind([first, self.row('#wait;100'), last], lines)[0], lines)
        snapshot = (self.refs / INDEX).read_bytes()
        edited = self.row('changed', 'J', 'English')
        result, report = self.bind([self.row('new', en='intro'), edited, self.row('B', en='B', branch=1)], lines)
        self.assertEqual(result, {2: 'one'})
        self.assertEqual(report['matched']['fallback:ja+en'], 1)
        self.assertEqual(report['unresolved'], {42: [3]})
        self.assertEqual(self.bind([last, first], lines)[0], {2: 'one', 1: 'two'})
        self.assertEqual(self.bind([first, last], lines)[0], {1: 'one', 2: 'two'})
        self.assertEqual((self.refs / INDEX).read_bytes(), snapshot)

    def test_legacy_migration_requires_original_group(self):
        digest = hashlib.sha256(json.dumps([0, 'K', 'J', 'E']).encode()).hexdigest()
        write_json(self.refs / 'groups.json', {'42': digest})
        lines = {1: 'edit'}
        self.assertEqual(self.bind([self.row('X', 'J', 'E')], lines)[0], {})
        self.assertFalse((self.refs / INDEX).exists())
        self.assertEqual(self.bind([self.row('K', 'J', 'E')], lines)[0], lines)
        self.assertTrue((self.refs / INDEX).exists())
        self.assertEqual(self.bind([], lines)[1]['unresolved'], {42: [1]})

    def test_repeated_dialogue_and_other_groups_are_not_unique(self):
        repeated = self.row('same', en='same')
        self.bind([repeated, repeated], {1: 'one'})
        result, report = self.bind([repeated, self.row('same', en='same', group=63)], {1: 'one'})
        self.assertFalse(result)
        self.assertEqual(report['unresolved'], {42: [1]})


if __name__ == '__main__':
    unittest.main()
