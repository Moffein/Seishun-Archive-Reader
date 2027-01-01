"""Shared file formats and locations. Run python -B tests/fan_files.py. Uses only temporary files."""
import gzip
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
from fan_translations import files
from fan_translations.paths import PACKS, ROOT, source_archive, valid_pack_id
from fan_cache import game_files

TEXT = {'1-1': 'say "yes"\nOK\\ \x7f 試験', '1-2': ' [wa:50] ', '1-3': ''}


class Files(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def assert_kept(self, path, old):
        """The previous file must survive, with nothing left beside it."""
        self.assertEqual(path.read_bytes(), old)
        self.assertEqual(list(self.root.iterdir()), [path])

    def test_json(self):
        path = self.root / 'a.json'
        for save in (files.write_json, files.replace_json):
            for indent in (None, 2):
                save(path, TEXT, indent=indent)
                self.assertEqual(files.read_json(path), TEXT)
                self.assertIn('試験'.encode(), path.read_bytes())
        self.assertEqual(list(self.root.iterdir()), [path])

    def test_files_saved_by_windows_editors(self):
        path = self.root / 'manifest.json'
        path.write_bytes(b'\xef\xbb\xbf{\r\n"id": "a"\r\n}\r\n')
        self.assertEqual(files.read_json(path), {'id': 'a'})
        path = self.root / '1.toml'
        path.write_bytes('\ufeff[translation]\r\n1-1 = "試"\r\n'.encode())
        self.assertEqual(files.read_table(path), {'1-1': '試'})

    def test_failed_replacements_keep_the_old_file(self):
        path = self.root / 'a.json'
        files.replace_json(path, {'old': 1})
        old = path.read_bytes()
        with self.assertRaises(TypeError):
            files.replace_json(path, {'new': object()})
        self.assert_kept(path, old)
        # Windows refuses to replace a file another program has open.
        with patch.object(Path, 'replace', side_effect=PermissionError), self.assertRaises(PermissionError):
            files.replace_json(path, {'new': 1})
        self.assert_kept(path, old)

    def test_index(self):
        path = self.root / 'Reference/names.json.gz'
        files.save_index(path, TEXT)
        self.assertEqual(files.load_index(path), TEXT)
        old = path.read_bytes()
        with self.assertRaises(TypeError):
            files.save_index(path, {'new': object()})
        self.assertEqual(path.read_bytes(), old)
        self.assertEqual(list(path.parent.iterdir()), [path])
        for damaged in (old[:len(old) // 2], old[:-20] + bytes(20), b'', b'text', gzip.compress(b'{')):
            path.write_bytes(damaged)
            with self.assertRaisesRegex(ValueError, 'Damaged reference file .*names.json.gz'):
                files.load_index(path)
        path.write_bytes(gzip.compress(b'[]'))
        with self.assertRaisesRegex(ValueError, 'Invalid reference'):
            files.load_index(path)

    def test_table(self):
        path = self.root / 'ScenarioScript/1.toml'
        for quote in (False, True):
            files.write_table(path, TEXT, quote_keys=quote)
            self.assertEqual(files.read_table(path), TEXT)
            self.assertNotIn(b'\r', path.read_bytes())
        self.assertTrue(path.read_bytes().startswith(b'[translation]\n"1-1" = "say'))
        odd = {'a b': 'x', '"]': 'y'}
        files.write_table(path, odd, quote_keys=True)
        self.assertEqual(files.read_table(path), odd)

    def test_table_validation(self):
        path = self.root / '1.toml'
        self.assertEqual(files.read_table(path), {})
        for text in ('', 'translation = 1', '[translation]\n1-1 = 2'):
            path.write_text(text)
            with self.assertRaisesRegex(ValueError, 'Invalid translation table'):
                files.read_table(path)
        path.write_text('[translation]\n1-1 = "open')
        with self.assertRaises(tomllib.TOMLDecodeError):
            files.read_table(path)

    def test_paths(self):
        self.assertEqual(source_archive(PACKS / 'a'), ROOT / 'Imports/a.zip')
        self.assertEqual(source_archive(self.root / 'Packs/a.b'), self.root / 'Imports/a.b.zip')
        for name, valid in [('a', True), ('msba-2_x', True), ('A', False), ('-a', False), ('a/b', False),
                            ('a\n', False), ('', False), ('a' * 64, True), ('a' * 65, False)]:
            self.assertEqual(valid_pack_id(name), valid, name)

    def test_shared_code_triggers_a_rebuild(self):
        tracked = {path.name for path in game_files()}
        for path in Path(files.__file__).parent.glob('*.py'):
            self.assertIn(path.name, tracked)


if __name__ == '__main__':
    unittest.main()
