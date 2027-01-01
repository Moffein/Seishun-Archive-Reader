"""Read both kinds of source ZIP. Run python -B tests/fan_archives.py. Uses only temporary files."""
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
import fan_items
import fan_labels
import fan_momotalk
import fan_names
from fan_translations import archives, scenario_rows, tables
import msba
import scenario_matching
from translation_source import build


def flat(count, values):
    """Encode one game row. Slots count from one, integers take eight bytes."""
    vtable = 4 + 2 * count
    root = 4 + vtable
    offsets, body, tail = [0] * count, b'', []
    for slot, value in values.items():
        offsets[slot - 1] = 4 + len(body)
        if isinstance(value, str):
            tail.append((root + 4 + len(body), value.encode()))
            body += bytes(4)
        else:
            body += struct.pack('<q', value)
    data = bytearray(struct.pack(f'<IHH{count}H', root, vtable, 4 + len(body), *offsets)
                     + struct.pack('<i', vtable) + body)
    for position, text in tail:
        struct.pack_into('<I', data, position, len(data) - position)
        data += struct.pack('<I', len(text)) + text + b'\0'
    return bytes(data)


def texts(start, *values, stride=1):
    return {start + i * stride: value for i, value in enumerate(values)}


NAMES = ('ko', 'ja', 'th', 'zh', 'en')
ROWS = {
    'ScenarioScript': [flat(13, {1: 11000, 2: 0, 9: '#wait;1'}),
                       flat(13, {1: 11000, 2: 1, **texts(9, *NAMES)})],
    'AcademyMessanger': [flat(17, {1: 5, 2: 6, 3: 7, 4: 2, **texts(13, *NAMES)})],
    'LocalizeCharProfile': [flat(102, {1: 7, **texts(2, *NAMES), **texts(14, *NAMES, stride=4)})],
    'Localize': [flat(6, {1: 45, **texts(2, *NAMES)})],
    'LocalizeEtc': [flat(11, {1: 46, **texts(2, *NAMES, stride=2), **texts(3, *NAMES, stride=2)})],
    'ScenarioCharacterName': [flat(14, {1: 47, **texts(3, *NAMES, stride=2), **texts(4, *NAMES, stride=2),
                                        14: 'Model'})],
    'Character': [flat(11, {1: 7, 2: 'Dev', 11: 46})],
}


class Archives(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch('builtins.print'))

    def replacement(self, rows=ROWS):
        path, target = self.root / 'ExcelDB.db', self.root / 'excel.zip'
        with closing(sqlite3.connect(path)) as db:
            for name, data in rows.items():
                db.execute(f'CREATE TABLE {name}DBSchema (Id INTEGER, Bytes BLOB)')
                db.executemany(f'INSERT INTO {name}DBSchema VALUES (?, ?)', enumerate(data))
            db.commit()
        build(path, target)
        return target

    def extract(self):
        folder, target = self.root / 'import', self.root / 'global.zip'
        folder.mkdir()
        for name, data in ROWS.items():
            (folder / (name + '.bin')).write_bytes(b''.join(struct.pack('<I', len(r)) + r for r in data))
        build(folder, target)
        return target

    def edit(self, path, change):
        """Rewrite source.json, keeping every other entry."""
        with zipfile.ZipFile(path) as archive:
            entries = {name: archive.read(name) for name in archive.namelist()}
        info = json.loads(entries['source.json'])
        change(info)
        entries['source.json'] = json.dumps(info)
        with zipfile.ZipFile(path, 'w') as archive:
            for name, data in entries.items():
                archive.writestr(name, data)

    def test_both_kinds_hold_the_same_evidence(self):
        with zipfile.ZipFile(self.replacement()) as raw, zipfile.ZipFile(self.extract()) as indexed:
            self.assertTrue(all(t.is_raw for t in archives.source_tables(raw)))
            self.assertFalse(any(t.is_raw for t in archives.source_tables(indexed)))
            for module in (fan_items, fan_labels, fan_momotalk, fan_names):
                index = module.archive_index(raw)
                self.assertEqual(index, module.archive_index(indexed), module.__name__)
                self.assertIn(fan_momotalk.fingerprint('en'), json.dumps(index), module.__name__)

    def test_edited_column_is_never_evidence(self):
        with zipfile.ZipFile(self.replacement()) as archive:
            for module in (fan_items, fan_labels, fan_momotalk, fan_names):
                self.assertNotIn(fan_momotalk.fingerprint('en'), json.dumps(module.archive_index(archive, 'en')))

    def test_unreadable_rows_are_counted(self):
        path = self.replacement({'Localize': [ROWS['Localize'][0], b'\1', flat(9, {1: 3})],
                                 'CharacterDialogBattlePass': [flat(24, texts(15, *NAMES))]})
        with zipfile.ZipFile(path) as archive:
            found = {t.name: t for t in archives.source_tables(archive)}
            skipped = Counter()
            self.assertEqual([key for key, _ in tables.raw_fields(found['Localize'], skipped)], [(45,)])
            self.assertEqual(skipped, {'Localize': 2})
            # Dialogue keys keep the row number and every SQL column except the payload.
            self.assertEqual([key for key, _ in tables.raw_fields(found['CharacterDialogBattlePass'])], [(1, 0)])

    def test_replacement_validation(self):
        path = self.replacement()
        wanted = ('ScenarioScript', 'Localize')
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(set(archives.replacement_tables(archive, wanted)), set(wanted))
        for change, message in [
                (lambda info: info['tables'].append(dict(name='Localize')), 'Ambiguous table Localize'),
                (lambda info: info.update(formatVersion=2), 'Expected a version 1'),
                (lambda info: info.update(formatVersion=1, source='Global reference'), 'Expected a version 1')]:
            self.edit(path, change)
            with zipfile.ZipFile(path) as archive, self.assertRaisesRegex(ValueError, message):
                archives.replacement_tables(archive, wanted)

    def test_scenario_positions_must_be_complete(self):
        path = self.replacement()

        def read():
            with zipfile.ZipFile(path) as archive:
                table = archives.replacement_tables(archive, ('ScenarioScript',))['ScenarioScript']
                return [row[:3] for row in scenario_rows.archived_rows(table)]

        self.assertEqual(read(), [(11000, 1, 0), (11000, 2, 1)])
        for key, value, message in [('rows', 3, 'Incomplete'), ('unparsed', 1, 'Unrecognized')]:
            self.edit(path, lambda info: next(
                t for t in info['tables'] if t['name'].startswith('ScenarioScript')).update({key: value}))
            with self.assertRaisesRegex(ValueError, message):
                read()

    def test_lost_scenario_index_is_rebuilt_from_the_zip(self):
        path = self.replacement()
        folder = self.root / 'Reference'
        folder.mkdir()
        hashes = {}
        scenario_rows.add_checksum(hashes, 11000, 2, 1, 'ko')
        expected = {'11000': hashes[11000].hexdigest()}
        row = scenario_rows.row_key(2, 1, 'ko', dict(zip(('ko', 'ja', 'th', 'zh-TW', 'en'), NAMES)))
        # A ZIP from another build, or a damaged one, must not become evidence.
        self.assertEqual(scenario_matching.references(folder, path, {'11000': 'other'}), {})
        broken = self.root / 'broken.zip'
        broken.write_bytes(b'not a ZIP')
        self.assertEqual(scenario_matching.references(folder, broken, expected), {})
        self.assertFalse(any(folder.iterdir()))
        self.assertEqual(scenario_matching.references(folder, path, expected), {'11000': [row]})
        self.assertEqual(scenario_matching.references(folder, broken, expected), {'11000': [row]})

    def test_msba_opens_its_reference_once(self):
        source = self.root / 'Mapped'
        source.mkdir()
        for name, data in {'ScenarioScript': {'11000_1': 'A'}, 'AcademyMessanger': {'5_6': 'B'},
                           'Localize': {'45': 'C'}, 'LocalizeEtc': {'46': {'NameEn': 'D', 'DescriptionEn': 'E'}},
                           'ScenarioCharacterName': {'47': {'NameEN': 'F'}}}.items():
            (source / (name + '.json')).write_text(json.dumps(data))
        reference = self.extract()
        with patch.object(msba.zipfile, 'ZipFile', wraps=zipfile.ZipFile) as opened:
            msba.install(source, reference=reference, root=self.root)
        self.assertEqual(opened.call_count, 1)
        saved = {path.name for path in (self.root / 'Packs/msba/Reference').glob('*.gz')}
        self.assertEqual(saved, {module.INDEX for module in (
            fan_items, fan_labels, fan_momotalk, fan_names, fan_momotalk.fan_profiles, scenario_matching)})


if __name__ == '__main__':
    unittest.main()
