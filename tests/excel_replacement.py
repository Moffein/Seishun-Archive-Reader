"""Run from the project root with python -B tests/excel_replacement.py."""
import contextlib
from argparse import Namespace
import json
from pathlib import Path
import sqlite3
import struct
import sys
import tempfile
import tomllib
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
from excel_replacement import discover, install
from fan_translations.paths import IMPORTS, PACKS
from fan_translations.pack_files import read_pack
from scenario_matching import anchor


def script(korean, english, branch=0):
    # FlatRow fixture with 13 slots and two language strings.
    data = bytearray(100)
    struct.pack_into('<IHH', data, 0, 40, 30, 60)
    struct.pack_into('<i4xqi', data, 40, 36, 11000, branch)
    for slot, offset in [(1, 8), (2, 16), (9, 44), (13, 56)]:
        struct.pack_into('<H', data, 6 + slot * 2, offset)
    for pos, value in [(84, korean), (96, english)]:
        encoded = value.encode()
        struct.pack_into('<I', data, pos, len(data) - pos)
        data.extend(struct.pack('<I', len(encoded)) + encoded + b'\0')
    return bytes(data)


def database(path, records):
    with contextlib.closing(sqlite3.connect(path)) as db:
        db.execute('CREATE TABLE ScenarioScriptDBSchema (Bytes BLOB)')
        db.executemany('INSERT INTO ScenarioScriptDBSchema VALUES (?)', [(row,) for row in records])
        db.execute('CREATE TABLE Future (Extra TEXT)')
        db.execute("INSERT INTO Future VALUES ('keep')")
        db.commit()


class Conversion(unittest.TestCase):
    def setUp(self):
        work = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(contextlib.chdir(work))
        self.args = Namespace(source=Path('test.db'), id='sample', column='en', language=None,
                              name=None, fallback=None, baseline=None)
        self.rows = [script('#old', ''), script('첫', 'first'), script('말', 'say "yes"\nOK')]
        database(self.args.source, self.rows)
        Path('.import').mkdir()

    def test_auto_import(self):
        folder = IMPORTS / 'My Pack'
        folder.mkdir(parents=True)
        self.args.source.rename(folder / 'ExcelDB.db')
        self.assertFalse(discover())
        archive = IMPORTS / 'my-pack.zip'
        self.assertTrue(archive.exists())
        stamp = archive.stat().st_mtime_ns
        script = PACKS / 'my-pack/ScenarioScript/11000.toml'
        script.write_text('manual edit')
        self.assertFalse(discover())
        self.assertEqual(script.read_text(), 'manual edit')
        self.assertEqual(stamp, archive.stat().st_mtime_ns)
        (PACKS / 'my-pack').rename('disabled')
        self.assertFalse(discover())
        self.assertFalse((PACKS / 'my-pack').exists())

    def test_round_trip(self):
        install(self.args)
        with zipfile.ZipFile(IMPORTS / 'sample.zip') as archive:
            self.assertEqual(json.loads(archive.read('Raw/0.jsonl')), ['keep'])
        self.args.source.unlink()
        folder = PACKS / 'sample'
        groups = read_pack(folder).groups
        self.assertEqual(groups[11000][3], 'say "yes"\nOK')
        for changed in (False, True):
            data = [script('#new', ''), script('첫', 'one', int(changed)), self.rows[2]]
            Path('.import/ScenarioScript.bin').write_bytes(
                b''.join(struct.pack('<I', len(row)) + row for row in data))
            test = groups.copy()
            anchor(folder, test, replacement=True)
            self.assertEqual(set(test[11000]), {3} if changed else {2, 3})
        with self.assertRaises(ValueError):
            install(self.args)

    def test_changes_only(self):
        self.args.baseline = Path('clean.db')
        database(self.args.baseline, self.rows[:2] + [script('말', 'old')])
        install(self.args)
        self.args.id = 'another'
        self.args.source = IMPORTS / 'sample.zip'
        self.args.baseline = IMPORTS / 'sample-baseline.zip'
        install(self.args)
        data = (PACKS / 'another/ScenarioScript/11000.toml').read_text('utf8')
        self.assertEqual(tomllib.loads(data)['translation'], {'11000-3': 'say "yes"\nOK'})

    def test_wrong_baseline(self):
        self.args.baseline = Path('other.db')
        database(self.args.baseline, self.rows[:2])
        with self.assertRaisesRegex(ValueError, 'Baseline row mismatch'):
            install(self.args)
        self.assertFalse((PACKS / 'sample').exists())


if __name__ == '__main__':
    unittest.main()
