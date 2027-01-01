"""Run with python tests/frulink.py. Builds its own tables and pictures, no game files required."""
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
import frulink
from game_assets import Asset, sprite
from table_rows import record
import ui_assets

REWARD = 77  # The number of this type of reward is not known, so the importer must not depend on it.


class FruLink(unittest.TestCase):
    def setUp(self):
        self.out = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'Assets'
        root = self.out.parent / 'game'
        (root / 'Preload/Windows').mkdir(parents=True)
        for name in ('assets-_mx-uis-atlas-1', 'uis-01_common-49_sns-snsprofile-1'):
            (root / f'Preload/Windows/{name}.bundle').touch()
        self.db = sqlite3.connect(':memory:')
        for table in ('SNSInfo', 'SNSPost', 'SNSProfile', 'ScenarioMode', 'ScenarioModeReward', 'Localize'):
            self.db.execute(f'CREATE TABLE {table}DBSchema (Bytes BLOB)')
        self.add('SNSInfo', _1=1, _2=201100, _4=51, _6=52)
        for number in (1, 2, 3):
            self.add('SNSProfile', _1=number, _3=f'UIs/SNSProfile/Icon_{number}', _4=10 + number, _5=20 + number,
                     **(dict(_6=1) if number == 1 else {}))
        self.add('SNSPost', _1=2, _2=1, _3=1, _5=2, _6=3000000002, _9=4, _11=5)
        self.add('SNSPost', _1=1, _2=1, _5=1, _6=101)
        self.add('SNSPost', _1=3, _2=1, _3=2, _5=1, _6=103)
        self.add('SNSPost', _1=4, _2=1, _4=3, _5=2, _6=104, _7=['UIs/SNSPostImg/Ad', 'UIs/SNSPostImg/Plain'])
        # The game attaches some replies to an older thread. Keep them where it shows them.
        self.add('SNSPost', _1=5, _2=1, _3=3, _5=1, _6=105)
        for number, name in ((1, 'first'), (2, 'second')):
            self.add('ScenarioMode', _1=201000 + number, _23=number)
            self.add('ScenarioModeReward', _1=number, _4=2, _5=number, _6=40)  # Not a post.
            self.add('ScenarioModeReward', _1=number, _4=2, _5=900 + number, _6=40)
        for post in (1, 2, 3, 4):
            self.add('ScenarioModeReward', _1=1 if post < 4 else 2, _4=REWARD, _5=post, _6=1)
        for key in (frulink.NAME, frulink.STATUS, 51, 52, 11, 12, 13, 21, 22, 23, 101, 3000000002, 103, 104, 105, 999):
            self.add('Localize', _1=key, _2=f'{key} ko', _3=f'{key} ja', _4=f'{key} th', _5=f'{key} tw', _6=str(key))
        names = sorted(frulink.SPRITES)
        picture = Image.new('RGBA', (4, 4), 'blue')
        self.assets = {
            'atlas': [Asset('Texture2D', 'SNS', image=Image.new('RGBA', (64, 64), 'red')),
                      Asset('MonoBehaviour', 'SNS', raw=b''.join(sprite(name, 8, 8, 16, 16) for name in names))],
            'sns': [Asset('Texture2D', name, image=picture)
                    for name in ('Icon_1', 'Icon_2', 'Icon_3', 'Ad', 'Ad_Kr', 'Plain')] + [Asset('Sprite', 'Icon_1')]}
        load = lambda path: SimpleNamespace(objects=self.assets['atlas' if 'atlas' in path.name else 'sns'])
        for module, name, value in ((frulink, 'out', self.out), (frulink, 'database', lambda: self.db),
                                    (frulink, 'root', root), (frulink, 'load_bundle', load),
                                    (ui_assets, 'root', root), (ui_assets, 'load_bundle', load)):
            self.enterContext(patch.object(module, name, value))

    def add(self, table, **slots):
        self.db.execute(f'INSERT INTO {table}DBSchema VALUES (?)', (record(**slots),))

    def run_import(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            complete = frulink.frulink()
        return complete, output.getvalue()

    def catalog(self):
        return json.loads((self.out / 'scenes/frulink.json').read_text('utf8'))

    def test_export(self):
        complete, output = self.run_import()
        self.assertTrue(complete)
        self.assertNotIn('Missing', output)
        data = self.catalog()
        self.assertEqual(data['posts'], [
            dict(id=1, profile=1, text=101, story=201001),
            dict(id=2, profile=2, text=3000000002, level=1, reposts=4, likes=5, story=201001),
            dict(id=3, profile=1, text=103, level=2, story=201001),
            dict(id=5, profile=1, text=105, level=3),
            dict(id=4, profile=2, text=104, images=['ad', 'plain'], repostedBy=3, story=201002)])
        self.assertEqual(data['profiles']['1'], dict(name=11, handle=21, icon='icon_1', verified=True))
        self.assertEqual(data['info'], dict(name=frulink.NAME, status=frulink.STATUS, title=51, description=52))
        self.assertEqual(data['versions'], {'ad': {'ko': 'ad_kr'}})
        # Fan translations use these keys, see ui_keys.catalog_keys.
        self.assertEqual(data['labels']['3000000002'], {'ko': '3000000002 ko', 'ja': '3000000002 ja',
                                                        'th': '3000000002 th', 'zh-TW': '3000000002 tw',
                                                        'en': '3000000002'})
        self.assertNotIn('999', data['labels'])
        saved = {path.stem for path in (self.out / 'covers').glob('*.webp')}
        self.assertEqual(saved, {'icon_1', 'icon_2', 'icon_3', 'ad', 'ad_kr', 'plain'}
                         | {name.lower() for name in frulink.SPRITES})

    def test_labels_of_the_game(self):
        self.assertEqual((frulink.NAME, frulink.STATUS), (895237490, 2841406387))

    def test_unknown_chapters(self):
        self.db.execute('DELETE FROM ScenarioModeRewardDBSchema')
        self.add('ScenarioModeReward', _1=1, _4=2, _5=3, _6=40)
        complete, output = self.run_import()
        self.assertTrue(complete)
        self.assertIn('Leaving out the chapter dividers', output)
        self.assertFalse(any('story' in post for post in self.catalog()['posts']))

    def test_missing_pictures_keep_the_posts(self):
        self.assets['sns'].pop(0)
        self.assets['atlas'].pop()
        complete, output = self.run_import()
        self.assertTrue(complete)
        self.assertIn('icon_1', output)
        self.assertEqual(len(self.catalog()['posts']), 5)

    def test_other_builds_are_skipped(self):
        for change in ('DROP TABLE SNSPostDBSchema', 'DELETE FROM SNSPostDBSchema', 'DELETE FROM SNSProfileDBSchema',
                       'DELETE FROM LocalizeDBSchema', 'DELETE FROM SNSInfoDBSchema'):
            with self.subTest(change):
                self.setUp()
                self.db.execute(change)
                complete, output = self.run_import()
                self.assertFalse(complete)
                self.assertIn('Skipping', output)
                self.assertFalse((self.out / 'scenes/frulink.json').exists())


if __name__ == '__main__':
    with patch.object(frulink.sqlcipher3, 'Error', sqlite3.Error):
        unittest.main()
