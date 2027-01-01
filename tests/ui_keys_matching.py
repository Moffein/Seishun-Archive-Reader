"""Run with python tests/ui_keys_matching.py from the project root."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
import ui_keys


class UiKeys(unittest.TestCase):
    def test_catalog(self):
        game = json.loads(ui_keys.CONFIG.read_text('utf8'))['game']
        refs = json.loads(ui_keys.REFERENCES.read_text('utf8'))
        numeric = {name: key for name, key in game.items() if isinstance(key, int)}
        self.assertEqual(numeric, {name: ref['id'] for name, ref in refs.items()})
        current = {str(ref['id']): ref['texts'] for ref in refs.values()}
        self.assertEqual(ui_keys.resolve(numeric, current), numeric)

    def test_moved_with_changed_english(self):
        ref = dict(id=1, texts=dict(en='old', ja='a', ko='b'), repeated=[])
        current = {'1': dict(en='other'), '2': dict(en='new', ja='a', ko='b')}
        self.assertEqual(ui_keys.resolve({'Reply': 1}, current, {'Reply': ref}), {'Reply': 2})
        # The old full table had another Japanese occurrence outside our subset.
        ref['repeated'] = ['ja']
        self.assertEqual(ui_keys.resolve({'Reply': 1}, current, {'Reply': ref}), {})

    def test_reused_id(self):
        ref = dict(id=1, texts=dict(ja='a', ko='b'), repeated=[])
        current = {'1': dict(ja='x', ko='y')}
        self.assertEqual(ui_keys.resolve({'Reply': 1}, current, {'Reply': ref}), {})


if __name__ == '__main__':
    unittest.main()
