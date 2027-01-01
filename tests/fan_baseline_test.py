"""Check that the baseline comparison notices real changes and nothing else."""
import contextlib
import gzip
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from fan_baseline import compare


class Compare(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.before, self.after = root / 'before', root / 'after'
        cache = dict(id='a', scenes={'1': {'digest': 'D', 'lines': {
            '1': {'text': 'One', 'timed': {'parts': [{'wait': 1, 'text': 'One'}]}}, '2': {'text': 'Two'}}}},
            labels={}, librarySignature={'x': '1'}, importFolder='A')
        self.write(self.before, 'Cache/a.json', cache)
        self.write(self.before, 'Cache/Reports/a.json', dict(rejected={'1': [3, 4]}))
        self.write(self.before, 'Packs/a/Reference/community-source.json', dict(source='s', stamp='1'))
        path = self.before / 'Packs/a/Reference/index.json.gz'
        path.write_bytes(gzip.compress(b'{"a": 1, "b": 2}', mtime=1))
        shutil.copytree(self.before, self.after)

    def write(self, root, name, data):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding='utf8')

    def edit(self, name, change):
        data = json.loads((self.after / name).read_text('utf8'))
        change(data)
        self.write(self.after, name, data)

    def changed(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            result = compare(self.before, self.after)
        self.output = output.getvalue()
        return result

    def test_layout_and_build_metadata_are_ignored(self):
        self.edit('Cache/a.json', lambda d: d.update(scenes=d.pop('scenes'), librarySignature={}, importFolder='B'))
        self.edit('Cache/Reports/a.json', lambda d: d['rejected']['1'].reverse())
        self.edit('Packs/a/Reference/community-source.json', lambda d: d.update(stamp='2'))
        (self.after / 'Packs/a/Reference/index.json.gz').write_bytes(gzip.compress(b'{"b":2,"a":1}', mtime=9))
        self.assertFalse(self.changed(), self.output if hasattr(self, 'output') else '')
        self.assertIn('note', self.output)

    def test_equal_counts_can_hide_a_change(self):
        def swap(data):
            lines = data['scenes']['1']['lines']
            lines['1'], lines['2'] = lines['2'], lines['1']
        self.edit('Cache/a.json', swap)
        self.assertTrue(self.changed())
        self.assertIn('scenes/1/lines/2/text', self.output)

    def test_small_changes(self):
        def wait(data):
            data['scenes']['1']['lines']['1']['timed']['parts'][0]['wait'] = 2
        for name, change in [
                ('Cache/a.json', wait),
                ('Cache/a.json', lambda d: d['scenes']['1']['lines'].pop('2')),
                ('Cache/a.json', lambda d: d.update(labels=None)),
                ('Cache/Reports/a.json', lambda d: d['rejected']['1'].pop()),
                ('Packs/a/Reference/community-source.json', lambda d: d.update(source='other'))]:
            with self.subTest(name=name):
                shutil.rmtree(self.after)
                shutil.copytree(self.before, self.after)
                self.edit(name, change)
                self.assertTrue(self.changed())

    def test_missing_pack(self):
        (self.after / 'Cache/a.json').unlink()
        self.assertTrue(self.changed())


if __name__ == '__main__':
    unittest.main()
