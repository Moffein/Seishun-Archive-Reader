"""Run with python tests/students.py. Builds its own tables and pictures, no game files required."""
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
import students
from game_assets import Asset
from table_rows import record

LANGUAGES = ('ko', 'ja', 'th', 'zh-TW', 'en')
TABLES = ('Character', 'LocalizeCharProfile', 'LocalizeCharProfileChange', 'LocalizeEtc', 'Localize',
          'CharacterWeapon', 'CharacterGear', 'Costume', 'CharacterDialog')
UI = 'UIs/01_Common/'


def texts(start, text, stride=1):
    return {f'_{start + index * stride}': f'{text} {language}' for index, language in enumerate(LANGUAGES)}


def profile(number, name):
    row = dict(_1=number, _102='')
    for start, field in ((7, 'full'), (33, 'club'), (38, 'year'), (43, 'age'), (49, 'birthday'), (54, 'height'),
                         (59, 'design'), (64, 'art'), (69, 'voice'), (78, 'hobby'), (93, 'intro')):
        row.update(texts(start, f'{name} {field}'))
    return record(**row, **texts(83, name + ' weapon', 2), **texts(84, name + ' about', 2),
                  _74='Korean ko', _75='Korean th', _76=' ', _77='Korean en')


def character(number, person, step=3, playable=1, npc=0):
    return record(_1=number, _3=number, _5=step, _10=playable, _11=number + 1, _13=npc, _24=5, _31=person)


def costume(number, rig, style=''):
    return record(_1=number, _12=f'UIs/03_Scenario/02_Character/CharacterSpine_{rig}',
                  _25=UI + '14_CharacterCollect/BG_Beach_Collection', _26=style and UI + '47_CombatStyle/' + style)


class Students(unittest.TestCase):
    def setUp(self):
        self.out = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'Assets'
        root = self.out.parent / 'game'
        (root / 'GameData/Windows').mkdir(parents=True)
        for folder in students.PICTURES:
            (root / f'GameData/Windows/uis-01_common-{folder}-1.bundle').touch()
        self.db = sqlite3.connect(':memory:')
        for table in TABLES:
            self.db.execute(f'CREATE TABLE {table}DBSchema (Bytes BLOB)')
        self.add('Character', character(100, 100), character(200, 100), character(201, 100), character(300, 300),
                 character(400, 400, step=2), character(500, 500, npc=1), character(600, 600, playable=0),
                 character(700, 700))
        self.add('LocalizeCharProfile', *(profile(number, f'P{number}') for number in (100, 200, 201, 300, 400, 1001)))
        self.add('LocalizeCharProfileChange', record(_1=100, _2=77, _3=1001), record(_1=300, _2=78, _3=3001))
        self.add('LocalizeEtc', *(record(_1=number, **texts(2, f'Name{number}', 2), **texts(3, 'Text', 2))
                                  for number in (101, 201, 202, 301, 900, 999)))
        self.add('Localize', *(record(_1=key, **texts(2, name)) for name, key in students.LABELS.items()),
                 record(_1=students.SCHOOLS[5], **texts(2, 'Abydos')), record(_1=5, **texts(2, 'Other')))
        self.add('CharacterWeapon', record(_1=100, _2=UI + '04_Weapon/Weapon_Icon_100'),
                 record(_1=300, _2=UI + '04_Weapon/Weapon_Icon_Lost'))
        self.add('CharacterGear', *(record(_2=100, _4=tier, _13=UI + '40_Gear/Gear_Icon_100', _14=900) for tier in (1, 2)))
        self.add('Costume', costume(100, 'OneND'), costume(200, 'two', 'CombatStyle_A'),
                 costume(201, 'NP_two', 'CombatStyle_B'), costume(300, 'three'))
        self.add('CharacterDialog', record(_1=200, _15='S2_04'), record(_1=300, _15='01'), record(_1=300, _15='S2_02'))
        picture = lambda name, size=(40, 30): Asset('Texture2D', name, Image.new('RGBA', size, '#1020304d'))
        self.assets = {'04_weapon': [picture('Weapon_Icon_100'), picture('Weapon_Icon_Unused')],
                       '40_gear': [picture('Gear_Icon_100')],
                       '14_charactercollect': [picture('BG_Beach_Collection'), Asset('Sprite', 'BG_Beach_Collection')],
                       '47_combatstyle': [picture('CombatStyle_A'), picture('CombatStyle_B')]}
        load = lambda path: SimpleNamespace(objects=self.assets[path.name.split('-')[2]])
        for name, value in (('out', self.out), ('root', root), ('database', lambda: self.db), ('load_bundle', load)):
            self.enterContext(patch.object(students, name, value))
        # The lines and the Voice Recap have tests of their own, student_lines.py and student_voices.py.
        self.lines = self.enterContext(patch.object(students.student_lines, 'lobby_lines', return_value=True))
        self.enterContext(patch.object(students.student_voices, 'voice_recap', return_value=True))

    def add(self, table, *rows):
        self.db.executemany(f'INSERT INTO {table}DBSchema VALUES (?)', ((row,) for row in rows))

    def run_import(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            complete = students.student_info()
        return complete, output.getvalue()

    def catalog(self):
        complete, output = self.run_import()
        self.assertTrue(complete, output)
        return json.loads((self.out / 'scenes/students.json').read_text('utf8')), output

    def test_students(self):
        catalog, output = self.catalog()
        # Unreleased students, NPCs and students without a profile are left out.
        self.assertEqual(list(catalog['students']), ['100', '200', '201', '300'])
        first = catalog['students']['100']
        self.assertEqual(first['rig'], 'one_spr')
        self.assertEqual(first['name']['en'], 'Name101 en')
        self.assertEqual(catalog['labels'][str(first['school'])]['en'], 'Abydos en')
        self.assertEqual((first['weapon'], first['background']), ('weapon_icon_100.webp', 'bg_beach_collection.webp'))
        self.assertEqual((first['item']['id'], first['item']['picture'], first['item']['name']['ja'],
                          first['item']['description']['ko']), (900, 'gear_icon_100.webp', 'Name900 ja', 'Text ko'))
        self.assertEqual({student['person'] for student in catalog['students'].values()}, {100, 300})
        self.assertIn('4 versions of 2 students, 1 weapons, 1 unique items', output)
        self.assertNotIn('5', catalog['labels'])
        self.assertEqual(catalog['ui'], students.LABELS)
        self.assertEqual(list(self.lines.call_args.args[1]), [100, 200, 201, 300])

    def test_profiles(self):
        catalog, _ = self.catalog()
        shown = {name: values['en'] for name, values in catalog['profiles']['100'].items()}
        self.assertEqual(shown, {
            'FullName': 'P100 full en', 'SchoolYear': 'P100 year en', 'CharacterAge': 'P100 age en',
            'Birthday': 'P100 birthday en', 'Height': 'P100 height en', 'Hobby': 'P100 hobby en',
            'WeaponName': 'P100 weapon en', 'WeaponDesc': 'P100 about en', 'ProfileIntroduction': 'P100 intro en',
            'Club': 'P100 club en', 'Designer': 'P100 design en', 'Illustrator': 'P100 art en',
            'CharacterVoice': 'P100 voice en', 'KoreanVoice': 'Korean en'})
        self.assertEqual(set(catalog['profiles']['100']['KoreanVoice']), {'ko', 'th', 'en'})

    def test_changed_profiles(self):
        catalog, _ = self.catalog()
        self.assertEqual(catalog['students']['100']['change'], {'story': 77, 'profile': 1001})
        self.assertEqual(catalog['profiles']['1001']['ProfileIntroduction']['en'], 'P1001 intro en')
        self.assertNotIn('change', catalog['students']['300'])

    def test_styles_replace_the_second_look(self):
        found = self.catalog()[0]['students']
        self.assertEqual({number: student['style'] for number, student in found.items() if 'style' in student},
                         {'200': 'combatstyle_a.webp', '201': 'combatstyle_b.webp'})
        self.assertEqual({number: student['look'] for number, student in found.items() if 'look' in student},
                         {'300': 'S2_01'})

    def test_pictures(self):
        catalog, output = self.catalog()
        self.assertIn("['weapon_icon_lost']", output)
        self.assertNotIn('weapon', catalog['students']['300'])
        self.assertEqual({path.name for path in (self.out / 'covers').iterdir()}, {
            'weapon_icon_100.webp', 'gear_icon_100.webp', 'bg_beach_collection.webp', 'combatstyle_a.webp',
            'combatstyle_b.webp'})
        with Image.open(self.out / 'covers/weapon_icon_100.webp') as picture:
            self.assertEqual((picture.size, picture.mode), ((40, 30), 'RGBA'))

    def test_other_builds_are_skipped(self):
        for change in ('DELETE FROM LocalizeCharProfileDBSchema', 'DROP TABLE CostumeDBSchema'):
            with self.subTest(change):
                self.db.execute('SAVEPOINT build')
                self.db.execute(change)
                # A skipped import closes the database.
                with patch.object(students, 'database', lambda: SimpleNamespace(execute=self.db.execute, close=lambda: None)):
                    complete, output = self.run_import()
                self.db.execute('ROLLBACK TO build')
                self.assertFalse(complete)
                self.assertIn('Skipping', output)
                self.assertFalse((self.out / 'scenes/students.json').exists())

    def test_unknown_profile_layout_is_skipped(self):
        self.add('Character', character(800, 800))
        self.add('LocalizeCharProfile', record(_1=800, _90=''))
        complete, output = self.run_import()
        self.assertFalse(complete)
        self.assertIn('unknown layout', output)


if __name__ == '__main__':
    with patch.object(students.sqlcipher3, 'Error', sqlite3.Error):
        unittest.main()
