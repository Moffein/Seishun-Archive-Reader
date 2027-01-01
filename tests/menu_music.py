"""Run with python tests/menu_music.py. Builds its own tables, no game files required."""
import contextlib
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
import menu_music
from table_rows import record

EVENT_LOBBY, SEASONAL, SHOP = 4142444202, 1196101403, 524141822


class MenuMusic(unittest.TestCase):
    def setUp(self):
        self.out = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.out / 'music').mkdir()
        self.db = sqlite3.connect(':memory:')
        for table in ('BGM', 'BGMUI', *menu_music.MINIGAMES):
            self.db.execute(f'CREATE TABLE {table}DBSchema (Bytes BLOB)')
        for song in (57, 214, 240, 293, 295, 361):
            self.add('BGM', _1=song, _3=[f'Audio/BGM/Theme_{song}', 'Audio/BGM/Other'])
            (self.out / f'music/theme_{song}.ogg').touch()
        self.add('BGM', _1=99, _3=['Audio/BGM/Theme_99'])  # Its file is missing.
        for screen, song, event in ((EVENT_LOBBY, 57, 801), (SEASONAL, 240, 80000), (SHOP, 361, 801),
                                    (EVENT_LOBBY, 99, 808), (EVENT_LOBBY, 57, 0)):
            self.add('BGMUI', _1=screen, _2=song, _5=event)
        self.add('MiniGameDreamTimeline', _2=836, _7=214)
        for song in (293, 295, 295):
            self.add('MinigameCCGLevel', _2=848, _5=song)
        self.add('MinigameJankenInfo', _1=860, _13=361)
        for name, value in (('out', self.out), ('database', lambda: self.db)):
            self.enterContext(patch.object(menu_music, name, value))

    def add(self, table, **slots):
        self.db.execute(f'INSERT INTO {table}DBSchema VALUES (?)', (record(**slots),))

    def run_import(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            complete = menu_music.menu_music()
        return complete, output.getvalue()

    def songs(self):
        return json.loads((self.out / 'scenes/menu-music.json').read_text('utf8'))

    def test_screens(self):
        self.assertEqual(menu_music.SCREENS, {EVENT_LOBBY, SEASONAL})

    def test_export(self):
        complete, output = self.run_import()
        self.assertTrue(complete)
        self.assertIn('theme_99.ogg', output)
        self.assertEqual(self.songs(), {
            'events': {'801': 'theme_57.ogg', '80000': 'theme_240.ogg'},
            'minigames': {'836': 'theme_214.ogg', '848': 'theme_295.ogg', '860': 'theme_361.ogg'}})

    def test_missing_minigame_table(self):
        self.db.execute('DROP TABLE MinigameCCGLevelDBSchema')
        self.assertTrue(self.run_import()[0])
        self.assertEqual(self.songs()['minigames'].keys(), {'836', '860'})

    def test_other_builds_are_skipped(self):
        self.db.execute('DROP TABLE BGMUIDBSchema')
        complete, output = self.run_import()
        self.assertFalse(complete)
        self.assertIn('Skipping', output)
        self.assertFalse((self.out / 'scenes/menu-music.json').exists())


if __name__ == '__main__':
    with patch.object(menu_music.sqlcipher3, 'Error', sqlite3.Error):
        unittest.main()
