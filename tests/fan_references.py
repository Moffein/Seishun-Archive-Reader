"""Follow a pack's saved references through damage, loss and game updates.

Run python -B tests/fan_references.py. Only the C# compiler is replaced. Uses only temporary files.
"""
from argparse import Namespace
from contextlib import chdir, closing, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sqlite3
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
import excel_replacement
from fan_archives import NAMES, ROWS, flat, texts
from fan_translations.files import load_index, write_json, write_table
from fan_translations.models import EXCELDB
import translation_packs as packs

# Each index with the report entry that asks for the ZIP. The scenario index is
# needed only after a group changes, so it has a test of its own.
MISSING = {
    'items-v1.json.gz': 'missingItemReference',
    'labels-v1.json.gz': 'missingLabelReference',
    'momotalk-v1.json.gz': 'missingMessageReference',
    'names-v1.json.gz': 'missingNameReference',
    'profile-owners-v1.json.gz': 'missingProfileReference',
}
SCENARIO = 'source-rows-v2.json.gz'
# Raw IDs that a game update can change, by table.
MOVED = {
    'Localize': [flat(6, {1: 145, **texts(2, *NAMES)})],
    'LocalizeEtc': [flat(11, {1: 146, **texts(2, *NAMES, stride=2), **texts(3, *NAMES, stride=2)})],
    'Character': [flat(11, {1: 7, 2: 'Dev', 11: 146})],
    'ScenarioCharacterName': [flat(14, {1: 147, **texts(3, *NAMES, stride=2), **texts(4, *NAMES, stride=2),
                                        14: 'Model'})],
    'AcademyMessanger': [flat(17, {1: 5, 2: 106, 3: 7, 4: 2, **texts(13, *NAMES)})],
}


class Workspace(unittest.TestCase):
    """A small game and small packs, compiled by the real startup code."""

    def setUp(self):
        self.enterContext(chdir(self.enterContext(tempfile.TemporaryDirectory())))
        Path('Assets/scenes').mkdir(parents=True)
        Path('Assets/library.json').write_text('[]')
        # One reward, so descriptions are checked as well.
        write_json(Path('Assets/scenes/valentines.json'), {'1': dict(item=1, localizeId=46)})
        self.extract(ROWS)
        self.requests = {}
        self.answers = {}  # Pack ID -> what the viewer returns, or an exception.

    def extract(self, tables):
        Path('.import').mkdir(exist_ok=True)
        for name, rows in tables.items():
            Path('.import', name + '.bin').write_bytes(b''.join(struct.pack('<I', len(r)) + r for r in rows))

    def write_database(self, path, tables):
        with closing(sqlite3.connect(path)) as db:
            for table, rows in tables.items():
                db.execute(f'CREATE TABLE {table}DBSchema (Bytes BLOB)')
                db.executemany(f'INSERT INTO {table}DBSchema VALUES (?)', [(row,) for row in rows])
            db.commit()

    def excel_pack(self, name='excel'):
        self.write_database('ExcelDB.db', ROWS)
        with redirect_stdout(io.StringIO()):
            excel_replacement.install(Namespace(source=Path('ExcelDB.db'), id=name, column='en', language=None,
                                                name=None, fallback=None, baseline=None))
        return packs.PACKS / name

    def native_pack(self, name='native', **manifest):
        folder = packs.PACKS / name
        write_table(folder / 'ScenarioScript/11000.toml', {'11000-2': 'edit'})
        write_table(folder / 'LocalizeExcel.toml', {'45-Text': 'edit'})
        write_table(folder / 'LocalizeEtcExcel.toml', {'46-Name': 'edit', '46-Description': 'edit'})
        write_table(folder / 'ScenarioCharacterNameExcel.toml', {'47-Name': 'edit', '47-Club': 'edit'})
        write_table(folder / 'AcademyMessangerExcel/7.toml', {'5-6': 'edit'})
        write_table(folder / 'LocalizeCharProfileExcel.toml', {'7-PersonalName': 'edit'})
        write_json(folder / 'manifest.json', dict(formatVersion=1, id=name, name=name, language='en',
                                                  fallback='en', **manifest))
        return folder

    def msba_pack(self, excel):
        """An MSBA pack converted without --reference, for the same scenario rows."""
        folder = self.native_pack('mapped', source='MSBA', column='en')
        refs = folder / 'Reference'
        refs.mkdir()
        write_json(refs / 'conversion.json', {})
        for name in ('source-groups.json', SCENARIO):
            (refs / name).write_bytes((excel / 'Reference' / name).read_bytes())
        return folder

    def start(self, code=0):
        """Launch once. Return the compiled packs and what was sent to the viewer."""
        def compile_fan(command, check):
            request = json.loads(Path(command[-2]).read_text('utf8'))
            self.requests[self.building] = request
            answer = self.answers.get(self.building, dict(scenes={}, text=request))
            if isinstance(answer, Exception):
                raise answer
            write_json(Path(command[-1]), answer)

        def build(folder, *args, **options):
            self.building = folder.name
            built.append(folder.name)
            return compile_pack(folder, *args, **options)

        built, compile_pack = [], packs.compile_pack
        with (patch.object(subprocess, 'run', compile_fan), patch.object(packs, 'compile_pack', build),
              patch.object(sys, 'argv', ['import', '--changed']), redirect_stdout(io.StringIO()),
              redirect_stderr(io.StringIO()) as errors):
            self.assertEqual(packs.main(), code, errors.getvalue())
        self.errors = errors.getvalue()
        return built

    def report(self, name):
        return json.loads((packs.CACHE / 'Reports' / (name + '.json')).read_text('utf8'))

    def result(self, name):
        """Everything the matchers decided. Reward text goes straight to the cache."""
        return self.requests[name], json.loads((packs.CACHE / (name + '.json')).read_text('utf8'))['items']

    def indexes(self, folder):
        return {path.name: load_index(path) for path in (folder / 'Reference').glob('*.gz')}


class References(Workspace):
    def test_generated_dependencies(self):
        self.native_pack()
        self.assertEqual(self.start(), ['native'])
        self.assertEqual(self.start(), [])
        for filename in ('t7.json', '87654.json'):
            path = Path('Assets/scenes') / filename
            for action in (lambda: path.write_text('[]'), lambda: path.write_text('[{}]'),
                           path.unlink, lambda: path.write_text('[]')):
                action()
                self.assertEqual(self.start(), ['native'], filename)
                self.assertEqual(self.start(), [])

    def test_every_field_is_exercised(self):
        """Guard the fixture. A field that never compiles would make the other tests empty."""
        for folder in (self.excel_pack(), self.native_pack()):
            self.start()
            request = self.requests[folder.name]
            for field in ('groups', 'labels', 'names', 'speakers', 'clubs', 'messages', 'personal'):
                self.assertTrue(request[field], (folder.name, field))
            self.assertEqual(self.report(folder.name)['valentineItems'], 1)
            self.assertEqual(set(self.indexes(folder)), {*MISSING, SCENARIO})

    def test_lost_indexes_are_rebuilt_from_the_zip(self):
        folder = self.excel_pack()
        self.start()
        expected, result = self.indexes(folder), self.result('excel')
        zip_path = packs.ROOT / 'Imports/excel.zip'
        for name, missing in MISSING.items():
            with self.subTest(name):
                (folder / 'Reference' / name).unlink()
                zip_path.rename('away.zip')
                self.assertEqual(self.start(), ['excel'])
                self.assertEqual(self.report('excel')[missing], 'excel.zip')
                # Never fall back to the installed game as evidence.
                self.assertNotIn(name, self.indexes(folder))
                if name != 'profile-owners-v1.json.gz':  # Only needed once a student moves.
                    self.assertNotEqual(self.result('excel'), result)
                self.assertEqual(self.start(), [])
                Path('away.zip').rename(zip_path)
                self.assertEqual(self.start(), ['excel'], 'Restoring the ZIP must trigger a retry')
                self.assertEqual(self.indexes(folder), expected)
                self.assertEqual(self.result('excel'), result)
                self.assertNotIn(missing, self.report('excel'))
                self.assertEqual(self.start(), [])

    def test_lost_scenario_index_after_a_game_update(self):
        folder = self.excel_pack()
        self.start()
        expected = self.indexes(folder)
        (folder / 'Reference' / SCENARIO).unlink()
        packs.ROOT.joinpath('Imports/excel.zip').rename('away.zip')
        blank = flat(13, {1: 11000, 2: 0, 9: '#wait;1'})
        self.extract({'ScenarioScript': [blank, *ROWS['ScenarioScript']]})
        self.start()
        self.assertEqual(self.report('excel')['missingScenarioReference'], 'excel.zip')
        self.assertEqual(self.requests['excel']['groups'], {})
        Path('away.zip').rename(packs.ROOT / 'Imports/excel.zip')
        self.assertEqual(self.start(), ['excel'])
        self.assertEqual(self.requests['excel']['groups'], {'11000': {'3': 'en'}})
        self.assertEqual(self.indexes(folder), expected)

    def test_damaged_index_stops_only_its_own_pack(self):
        folder, other = self.native_pack('a'), self.native_pack('b')
        self.assertEqual(self.start(), ['a', 'b'])
        cache = (packs.CACHE / 'a.json').read_bytes()
        for name in (*MISSING, SCENARIO):
            with self.subTest(name):
                path = folder / 'Reference' / name
                good = path.read_bytes()
                path.write_bytes(good[:len(good) // 2])
                damaged = path.read_bytes()
                self.extract({'Localize': MOVED['Localize'] if name < 'm' else ROWS['Localize']})
                (other / 'note.txt').write_text(name)
                self.assertEqual(self.start(code=1), ['a', 'b'])
                self.assertIn(name, self.errors)
                self.assertEqual((packs.CACHE / 'a.json').read_bytes(), cache)
                # Recording the current game instead would hide earlier changes.
                self.assertEqual(path.read_bytes(), damaged)
                path.write_bytes(good)
                self.extract({'Localize': ROWS['Localize']})
                self.assertIn('a', self.start())

    def test_band_catalog_refresh(self):
        self.check_catalog('band')

    def test_frulink_catalog_refresh(self):
        self.check_catalog('frulink')

    def check_catalog(self, name):
        self.native_pack()
        self.start()
        catalog = Path(f'Assets/scenes/{name}.json')
        for text, expected in [('en', True), ('unrelated', False), (None, False), ('en', True)]:
            if text is None:
                catalog.unlink()
            else:
                write_json(catalog, {'labels': {'45': {'en': text}}})
            self.assertEqual(self.start(), ['native'])
            self.assertEqual(f'{name}.45' in self.requests['native']['uiKeys'], expected)
            self.assertEqual(self.start(), [])

    def test_decagrammaton_band_label(self):
        source = packs.IMPORTS / 'example'
        for branch, label in [('TL-TEXT', 'Practice'), ('RAW-TEXT-JP-Jp', 'ja')]:
            write_table(source / branch / 'ScenarioScript/11000.toml', {'11000-2': 'Text'})
            write_table(source / branch / 'LocalizeExcel.toml', {'45': label})
        write_json(Path('Assets/scenes/band.json'), {'labels': {'45': {'ja': 'ja'}}})
        self.start()
        request = self.requests['example']
        self.assertEqual(request['uiKeys']['band.45'], 45)
        self.assertEqual(request['labels']['45'], 'Practice')

    def test_first_install_stays_the_reference(self):
        excel = self.excel_pack()
        folders = [self.native_pack(), self.msba_pack(excel), excel]
        self.start()
        saved = {f.name: {p.name: p.read_bytes() for p in (f / 'Reference').glob('*.gz')} for f in folders}
        for tables in (MOVED, ROWS, MOVED):
            moved = tables is MOVED
            self.extract(tables)
            label = 145 if moved else 45
            write_json(Path('Assets/scenes/band.json'), {'labels': {str(label): {'ja': 'ja'}}})
            write_json(Path('Assets/scenes/valentines.json'), {'1': dict(item=1, localizeId=146 if moved else 46)})
            self.start()
            for folder in folders:
                with self.subTest(folder.name, moved=moved):
                    request, items = self.result(folder.name)
                    self.assertEqual(set(items.get('1', ())), {'name', 'description'})
                    self.assertEqual(set(request['labels']), {str(label)})
                    self.assertEqual(request['uiKeys'][f'band.{label}'], label)
                    self.assertEqual(set(request['names']), {'146' if moved else '46'})
                    self.assertEqual(set(request['speakers']), {'147' if moved else '47'})
                    self.assertEqual(set(request['messages']), {'7-5-106' if moved else '7-5-6'})
                    self.assertEqual({p.name: p.read_bytes() for p in (folder / 'Reference').glob('*.gz')},
                                     saved[folder.name])

    def test_only_native_packs_add_new_ids(self):
        folder, mapped = self.native_pack(), self.msba_pack(self.excel_pack())
        self.start()
        before, mapped_before = self.indexes(folder), self.indexes(mapped)
        self.extract({'ScenarioCharacterName': ROWS['ScenarioCharacterName'] + [
            flat(14, {1: 48, **texts(3, 'new', 'new', 'new', 'new', 'new', stride=2), 14: 'Other'})]})
        for pack in (folder, mapped):
            write_table(pack / 'ScenarioCharacterNameExcel.toml', {'47-Name': 'edit', '48-Name': 'later'})
        self.start()
        after = self.indexes(folder)
        self.assertEqual(self.requests['native']['speakers'], {'47': 'edit', '48': 'later'})
        self.assertIn('48', after['names-v1.json.gz']['speakers'])
        after['names-v1.json.gz']['speakers'].pop('48')
        after['names-v1.json.gz']['clubs'].pop('48', None)
        self.assertEqual(after, before)
        # MSBA translated a complete game. An unknown ID there has no evidence.
        self.assertEqual(self.requests['mapped']['speakers'], {'47': 'edit'})
        self.assertEqual(self.indexes(mapped), mapped_before)

    def test_sources(self):
        # The archives module decides by this exact spelling.
        folder = self.excel_pack()
        self.assertEqual(json.loads((folder / 'manifest.json').read_text())['source'], EXCELDB)


if __name__ == '__main__':
    unittest.main()
