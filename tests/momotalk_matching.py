"""Run with python -B tests/momotalk_matching.py from the project root."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
import fan_momotalk as momo


def original():
    index = {}
    momo.add(index, '7-10-1', 2, dict(en='Hello', ja='J', ko='K'))
    momo.add(index, '7-StatusMessage', 'StatusMessage', dict(ja='Status'))
    momo.add(index, '7-PersonalName', 'PersonalName', dict(en='Name'))
    return index


class Matching(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.root / 'Packs' / 'pack'
        self.refs = self.folder / 'Reference'
        self.refs.mkdir(parents=True)
        # Profile ownership has its own tests. Never read the installed Character table here.
        self.enterContext(patch.object(momo.fan_profiles, 'installed', return_value={}))

    def write_edits(self, jp):
        folder = self.refs / 'TL-TEXT' if jp else self.folder
        chats = folder / momo.CHAT
        chats.mkdir(parents=True, exist_ok=True)
        key = '7-1' if jp else '10-1'
        (chats / '7.toml').write_text(f'[translation]\n{key} = "Edit"')
        field = '7-StatusMessage'
        if jp:
            profiles = folder / momo.PROFILE
            profiles.mkdir()
            path = profiles / '7.toml'
            field += 'Jp'
        else:
            path = folder / (momo.PROFILE + '.toml')
        path.write_text(f'[translation]\n{field} = "S"\n7-PersonalName = "N"')

    def test_all_formats(self):
        for source in ('Native', 'MSBA', 'ExcelDB Replacement', 'JP'):
            with self.subTest(source=source):
                jp = source == 'JP'
                self.write_edits(jp)
                if jp:
                    for lang, value in [('japanese', 'J'), ('english', 'Hello')]:
                        data = {momo.CHAT: {'7-1': value}, momo.PROFILE: {'7-StatusMessageJp': 'Status'}}
                        (self.refs / f'momo-{lang}.json').write_text(json.dumps(data))
                elif source == 'Native':
                    with patch.object(momo, 'installed', return_value=original()):
                        momo.overlays(self.folder, False, {})
                else:
                    momo.save(self.refs, original())
                current = original()
                del current['7-10-1']
                momo.add(current, '7-10-8', 2, dict(en='Hello', ja='J'))
                current['7-StatusMessage'] = ['StatusMessage', {'ja': 'changed'}]
                report = {}
                with patch.object(momo, 'installed', return_value=current):
                    result = momo.overlays(self.folder, jp, report, {'source': source})
                self.assertEqual(result['messages'], {'7-10-8': 'Edit'})
                self.assertIn('7-10-8', report['movedMessages'].values())
                self.assertFalse(result['statuses'])
                self.assertTrue(report['unmatchedProfiles'])
                if not jp:
                    self.assertEqual(result['personal'], {7: 'N'})

    def test_unavailable_thread_extension(self):
        current = {'10001-1-100010010': None, '10001-1-100010030': None}
        for source in ('Native', 'MSBA', 'ExcelDB Replacement', 'JP'):
            jp = source == 'JP'
            prefix = '10001-' if jp else '10001-1-'
            edits = {prefix + str(n): 'Edit' for n in (100010020, 100010040, 100010050)}
            report = {}
            with self.subTest(source=source), patch.object(momo, 'installed', return_value=current), \
                    patch.object(momo, 'read_edits', return_value=edits), \
                    patch.object(momo, 'rows') as rows:
                row = rows.return_value = [unittest.mock.Mock()]
                row[0].int64.return_value = 1000106
                result = momo.overlays(self.folder, jp, report, {'source': source}, {1000115: {1: 'Story'}})
                self.assertFalse(result['messages'])
                self.assertEqual(len(report['unmatchedMessages']), 3)
                self.assertEqual(report['absentMessages'], report['unmatchedMessages'][1:])

    def test_legacy_thread_and_uncertain_tails(self):
        current = {'20001-1-2394': None}
        edits = ['20001-200010010', '20001-200010020']
        with patch.object(momo, 'rows') as rows:
            row = unittest.mock.Mock()
            rows.return_value = [row]
            row.int64.return_value = 2000109
            def absent(keys, matches=None):
                return momo.unavailable_tails(current, keys, matches or {}, {2000115})
            self.assertEqual(absent(edits), set(edits))
            self.assertFalse(absent(edits[:1]))
            self.assertFalse(absent(edits + ['20001-200010040']))
            self.assertFalse(absent(edits, {edits[1]: '20001-1-2394'}))
            row.int64.return_value = 2000115
            self.assertFalse(absent(edits))
            rows.return_value = []
            self.assertFalse(absent(edits))

    def test_no_guessing(self):
        old = original()
        def matches(current):
            return momo.match({'7-10-1': 'Edit'}, old, current, False)[0]
        for key, kind in [('8-10-2', 2), ('7-11-2', 2), ('7-10-2', 3), ('7-10-1', 3)]:
            self.assertFalse(matches({key: [kind, old['7-10-1'][1]]}))
        new = {}
        momo.add(new, '7-10-3', 2, dict(ko='K'))
        self.assertFalse(matches(new))
        momo.add(new, '7-10-2', 2, dict(en='Hello', ja='J'))
        self.assertFalse(matches(new))
        new['7-10-3'] = new['7-10-2']
        self.assertFalse(matches(new))
        self.assertTrue(matches({'7-10-1': [2, {'ja': momo.fingerprint('J')}]}))

    def test_edited_column_never_votes(self):
        old = {}
        momo.add(old, '7-10-1', 2, dict(ja='old', en='Hello'), exclude='en')
        self.assertFalse(momo.match(old, old, original(), False)[0])

    def test_competing_edits_cannot_overwrite_a_message(self):
        old = {}
        momo.add(old, '7-10-2', 2, dict(ko='K', ja='J'))
        momo.add(old, '7-10-3', 2, dict(en='Hello', th='T'))
        current = {}
        momo.add(current, '7-10-1', 2, dict(ko='K', ja='J', en='Hello', th='T'))
        self.assertFalse(momo.match(old, old, current, False)[0])
        old['7-10-1'] = [2, {'zh-TW': 'other'}]
        current['7-10-1'][1]['zh-TW'] = 'other'
        self.assertEqual(momo.match(old, old, current, False)[0], {'7-10-1': '7-10-1'})

    def test_native_rebuild_keeps_original_source(self):
        edits = {'7-10-1': 'Edit'}
        saved = momo.native_index(self.folder, edits, original())
        self.assertEqual(momo.native_index(self.folder, edits, {}), saved)
        self.assertNotIn('7-StatusMessage', saved)


if __name__ == '__main__':
    unittest.main()
