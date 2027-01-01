"""Run with python tests/band_stories.py. Builds its own tables and atlas, no game files required."""
import contextlib
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
import band_stories
from game_assets import Asset, sprite
from table_rows import record
import ui_assets


class BandStories(unittest.TestCase):
    def setUp(self):
        self.out = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'Assets'
        root = self.out.parent / 'game'
        (root / 'Preload/Windows').mkdir(parents=True)
        (root / 'Preload/Windows/assets-_mx-uis-atlas-1.bundle').touch()
        self.db = sqlite3.connect(':memory:')
        for table in ('Parameter', 'CollectionScenario', 'Ending', 'ReplayScenario'):
            self.db.execute(f'CREATE TABLE MiniGameDream{table}DBSchema (EventContentId INTEGER, Bytes BLOB)')
        self.db.execute('CREATE TABLE LocalizeDBSchema (Bytes BLOB)')
        self.add('Parameter', _3=1, _4=4000000071, _5='Dream_Icon_Vocal')
        self.add('Parameter', _3=2, _4=72, _5='Dream_Icon_Trust')
        self.add('Parameter', event=999, _3=3, _4=5, _5='Other')
        self.add('CollectionScenario', _4=('i', [2, 1]), _5=('q', [5, 3000000000]), _6=11034030)
        self.add('Ending', _5=11434010, _6=('i', [1]), _7=('q', [100]))
        self.add('ReplayScenario', _2=11034030, _4=73)
        for key, text in ((4000000071, 'Vocal'), (72, 'Trust'), (73, 'Practice'), (74, 'Unused')):
            self.db.execute('INSERT INTO LocalizeDBSchema VALUES (?)', (record(
                _1=key, _2=text + ' ko', _3=text + ' ja', _4=text + ' th', _5=text + ' tw', _6=text),))
        sheet = Image.new('RGBA', (64, 32), 'red')
        sheet.paste('blue', (32, 8, 48, 24))
        self.assets = [Asset('Texture2D', 'Dreammaker', image=sheet),
                       Asset('Texture2D', 'Unrelated', image=Image.new('RGBA', (1, 1))),
                       Asset('MonoBehaviour', 'Dreammaker', raw=b'\0' * 8 + sprite('Dream_Icon_Vocal', 32, 8, 16, 16)
                             + sprite('Dream_Icon_Trust', 0, 0, 8, 10))]
        for module, name, value in ((band_stories, 'out', self.out), (band_stories, 'database', lambda: self.db),
                                    (ui_assets, 'root', root),
                                    (ui_assets, 'load_bundle', lambda path: SimpleNamespace(objects=self.assets))):
            self.enterContext(patch.object(module, name, value))

    def add(self, table, event=836, **slots):
        self.db.execute(f'INSERT INTO MiniGameDream{table}DBSchema VALUES (?, ?)', (event, record(**slots)))

    def run_import(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            complete = band_stories.band_stories()
        return complete, output.getvalue()

    def catalog(self):
        return json.loads((self.out / 'scenes/band.json').read_text('utf8'))

    def test_export(self):
        self.assertTrue(self.run_import()[0])
        data = self.catalog()
        self.assertEqual(data['stats'], {'1': dict(label=4000000071, icon='Dream_Icon_Vocal'),
                                         '2': dict(label=72, icon='Dream_Icon_Trust')})
        self.assertEqual(data['requirements'], {'11034030': [[2, 5], [1, 3000000000]]})
        self.assertEqual(data['endings'], {'11434010': [[1, 100]]})
        self.assertEqual(data['replay'], {'11034030': 73})
        self.assertEqual(data['labels'].keys(), {'4000000071', '72', '73'})
        self.assertEqual(data['labels']['72'], {'ko': 'Trust ko', 'ja': 'Trust ja', 'th': 'Trust th',
                                                'zh-TW': 'Trust tw', 'en': 'Trust'})
        with Image.open(self.out / 'covers/dream_icon_vocal.webp') as icon:
            self.assertEqual((icon.size, icon.convert('RGB').getcolors()), ((16, 16), [(256, (0, 0, 255))]))

    def test_missing_icons_keep_the_text(self):
        self.assets[2].raw = sprite('Dream_Icon_Vocal', 60, 8, 16, 16)  # Reaches past the sheet.
        complete, output = self.run_import()
        self.assertTrue(complete)
        self.assertIn('Missing Like No Tomorrow icons', output)
        self.assertEqual({stat['icon'] for stat in self.catalog()['stats'].values()}, {''})

    def test_other_builds_are_skipped(self):
        for change in ('DELETE FROM MiniGameDreamEndingDBSchema', 'DELETE FROM LocalizeDBSchema',
                       'DROP TABLE MiniGameDreamParameterDBSchema'):
            with self.subTest(change):
                self.setUp()
                self.db.execute(change)
                complete, output = self.run_import()
                self.assertFalse(complete)
                self.assertIn('Skipping', output)
                self.assertFalse((self.out / 'scenes/band.json').exists())


if __name__ == '__main__':
    with patch.object(band_stories.sqlcipher3, 'Error', sqlite3.Error):
        unittest.main()
