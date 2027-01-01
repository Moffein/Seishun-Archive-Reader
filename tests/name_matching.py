"""Run with python -B tests/name_matching.py."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
import fan_names as names


def record(key=1, student=10, model='CH10', speaker='Anna', club='Club', title='Anna (Dress)'):
    def text(value):
        return {'ja': value, 'ko': value, 'en': value}
    return [('Character', dict(id=key, student=student, dev=model)),
            ('ScenarioCharacterName', dict(id=key, model=model, speakers=text(speaker), clubs=text(club))),
            ('LocalizeEtc', dict(id=key, names=text(title)))]


def edits():
    return {'speakers': {1: 'A'}, 'clubs': {1: 'School'}, 'names': {1: 'A (Dress)'}}


class Names(unittest.TestCase):
    def check(self, current):
        menus = edits()
        names.apply(menus, names.build(record()), names.build(current), {})
        return menus

    def test_same_name_different_outfit(self):
        self.assertFalse(any(self.check(record(model='CH11')).values()))
        self.assertFalse(self.check(record(student=11))['names'])
        self.assertFalse(self.check(record(title='Anna (Maid)'))['names'])

    def test_actor_and_club(self):
        menus = self.check(record(speaker='Other'))
        self.assertFalse(menus['speakers'])
        self.assertFalse(menus['clubs'])
        menus = self.check(record(club='Another'))
        self.assertEqual(menus['speakers'], {1: 'A'})
        self.assertFalse(menus['clubs'])

    def test_unique_move(self):
        moved = self.check(record(key=-2))
        self.assertEqual(moved, {k: {-2: v[1]} for k, v in edits().items()})
        self.assertFalse(any(self.check(record(key=2) + record(key=3)).values()))

    def test_no_vote_from_replacement_column(self):
        source = names.build(record(), 'en')
        current = names.build(record(speaker='Other'))
        current['speakers']['1'][1]['en'] = names.fingerprint('Anna')
        self.assertFalse(names.compatible(source['speakers']['1'], current['speakers']['1']))

    def test_one_language_is_not_enough_for_id_change(self):
        source = names.build(record())
        current = names.build(record(key=2))
        current['names']['2'][1] = {'ja': names.fingerprint('Anna (Dress)')}
        menus = edits()
        names.apply(menus, source, current, {})
        self.assertFalse(menus['names'])

    def test_persistent_reference(self):
        with tempfile.TemporaryDirectory() as temp:
            pack = Path(temp)
            with patch.object(names, 'installed', return_value=names.build(record())):
                names.verify(pack, {}, edits(), False, {})
            path = pack / 'Reference' / names.INDEX
            original = path.read_bytes()
            for manifest in ({}, {'source': 'MSBA'}, {'source': 'ExcelDB Replacement'}):
                menus = edits()
                with patch.object(names, 'installed', return_value=names.build(record(key=3))):
                    verified = names.verify(pack, manifest, menus, False, {})
                self.assertEqual(verified['names'], {3: 'A (Dress)'})
                self.assertEqual(menus, edits())
                self.assertEqual(path.read_bytes(), original)


if __name__ == '__main__':
    unittest.main()
