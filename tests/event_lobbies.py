"""Run with python tests/event_lobbies.py. Builds its own tables and pictures, no game files required."""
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
import event_lobbies
from game_assets import Asset
from table_rows import record

FOLDER = 'UIs/01_Common/27_EventContent/Main_BgImage/'


class EventLobbies(unittest.TestCase):
    def setUp(self):
        self.out = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'Assets'
        root = self.out.parent / 'game'
        (root / 'GameData/Windows').mkdir(parents=True)
        for folder in ('main_bgimage-1', 'seasonal-1'):
            (root / f'GameData/Windows/uis-01_common-27_eventcontent-{folder}.bundle').touch()
        self.db = sqlite3.connect(':memory:')
        self.db.execute('CREATE TABLE EventContentSeasonDBSchema (Bytes BLOB)')
        for event, name in ((801, 'Event_Main_Stage_Bg_801'), (805, 'Event_Main_Stage_Bg_805'),
                            (835, 'Event_Main_Stage_Bg_801'), (835, 'Event_Main_Shop_Bg_835'),
                            (835, 'Event_Main_Stage_Bg_835'), (840, 'Event_Main_Stage_Bg_805'),
                            (852, 'Event_Main_Stage_Bg_292'), (854, 'Event_Main_Shop_Bg_854'),
                            (80000, 'Event_Main_Stage_Bg_80000')):
            self.db.execute('INSERT INTO EventContentSeasonDBSchema VALUES (?)', (record(_1=event, _28=FOLDER + name),))
        self.assets = {
            'main_bgimage': [Asset('Texture2D', f'Event_Main_Stage_Bg_{number}', Image.new('RGBA', (2048, 1439), '#1020304d'))
                             for number in (801, 805, 835)] + [Asset('Sprite', 'Event_Main_Stage_Bg_292'),
                                                               Asset('Texture2D', 'Event_Main_Shop_Bg_835')],
            'seasonal': [Asset('Texture2D', 'Img_Seasonal_Bg', Image.new('RGBA', (2048, 861)))]}
        load = lambda path: SimpleNamespace(objects=self.assets[path.name.split('-')[3]])
        for name, value in (('out', self.out), ('root', root), ('database', lambda: self.db), ('load_bundle', load)):
            self.enterContext(patch.object(event_lobbies, name, value))

    def run_import(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            complete = event_lobbies.event_lobbies()
        return complete, output.getvalue()

    def test_export(self):
        complete, output = self.run_import()
        self.assertTrue(complete)
        self.assertIn("['Event_Main_Stage_Bg_292']", output)
        self.assertEqual(json.loads((self.out / 'scenes/event-lobbies.json').read_text('utf8')), {
            '801': 'event_main_stage_bg_801.webp', '805': 'event_main_stage_bg_805.webp',
            '835': 'event_main_stage_bg_835.webp', '840': 'event_main_stage_bg_805.webp',
            '80000': 'img_seasonal_bg.webp', '80001': 'img_seasonal_bg.webp'})
        self.assertEqual(len(list((self.out / 'covers').iterdir())), 4)
        with Image.open(self.out / 'covers/event_main_stage_bg_801.webp') as picture:
            self.assertEqual((picture.size, picture.mode), ((1280, 899), 'RGB'))
        with Image.open(self.out / 'covers/img_seasonal_bg.webp') as picture:
            self.assertEqual(picture.mode, 'RGBA')

    def test_other_builds_are_skipped(self):
        self.db.execute('DROP TABLE EventContentSeasonDBSchema')
        complete, output = self.run_import()
        self.assertFalse(complete)
        self.assertIn('Skipping', output)
        self.assertFalse((self.out / 'scenes/event-lobbies.json').exists())


if __name__ == '__main__':
    with patch.object(event_lobbies.sqlcipher3, 'Error', sqlite3.Error):
        unittest.main()
