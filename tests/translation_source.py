"""Run with python -B tests/translation_source.py from the project root."""
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from collections import Counter
from contextlib import closing

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
from translation_source import build, reference


class Row:
    def __init__(self, count, key):
        self.count = count
        self.key = key

    def int64(self, slot):
        return self.key

    def int32(self, slot):
        return 0

    def text(self, slot):
        return str(slot)


class Sources(unittest.TestCase):
    def test_outfits_and_layouts(self):
        old = reference('LocalizeCharProfile', Row(96, 10049), None)
        new = reference('LocalizeCharProfile', Row(102, 10091), None)
        self.assertNotEqual(old['student'], new['student'])
        self.assertEqual(old['WeaponDesc']['en'], '86')
        self.assertEqual(new['WeaponName']['en'], '91')
        self.assertEqual(new['WeaponDesc']['en'], '92')
        self.assertIsNone(reference('LocalizeCharProfile', Row(120, 1), None))

    def test_group_numbering(self):
        positions = Counter()
        lines = [reference('ScenarioScript', Row(13, group), positions)['line']
                 for group in (100, 100, 200, 100)]
        self.assertEqual(lines, [1, 2, 1, 3])

    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            dbpath = Path(folder) / 'example.db'
            target = Path(folder) / 'example.zip'
            with closing(sqlite3.connect(dbpath)) as db:
                db.executescript("""
                    CREATE TABLE Future (Id INTEGER PRIMARY KEY, Bytes BLOB, Description TEXT);
                    INSERT INTO Future VALUES (1, X'00FF', '試験');
                    CREATE TABLE CharacterDialogDBSchema (Bytes BLOB);
                    INSERT INTO CharacterDialogDBSchema VALUES (X'01');
                """)
            before = dbpath.read_bytes()
            build(dbpath, target)
            self.assertEqual(before, dbpath.read_bytes())
            with zipfile.ZipFile(target) as archive:
                tables = json.loads(archive.read('source.json'))['tables']
                self.assertEqual(tables[0]['unparsed'], 1)
                self.assertEqual(json.loads(archive.read('Raw/1.jsonl')),
                                 [1, {'base64': 'AP8='}, '試験'])
            with self.assertRaises(FileExistsError):
                build(dbpath, target)


if __name__ == '__main__':
    unittest.main()
