"""Run with python tests/student_voices.py. Builds its own tables and recordings, no game files required."""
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
import extract
import student_lines
import student_voices
from student_voices import LABELS, title_id
from table_rows import record

LANGUAGES = ('ko', 'ja', 'th', 'zh-TW', 'en')
NORMAL, COMBAT = 4, 9  # Numbers of the tabs in this build.
STUDENTS = {7: dict(person=7), 8: dict(person=8, style='a'), 9: dict(person=8, style='b')}
TITLES = ('Title', 'Growup_1', 'Attack_1', 'Attack_2', 'Lobby_1', 'Lobby_2')
LINKS = ((8, 9), (7, 300))  # A second style, and a vehicle.


def texts(first, text):
    return {f'_{first + i}': f'{text} {language}' for i, language in enumerate(LANGUAGES)}


def subtitle(student, name, key, text):
    return record(_1='CVGroup_' + name, _2=student, _3=key, **texts(7, text))


def dialog(student, name, order, voices, released=3, visible=1):
    return record(_1=student, _3=order, _4=released, **texts(16, 'bubble'), _21=('I', voices), _25=visible,
                  _29='CVGroup_' + name)


def event(student, number, name, order, voices):
    return record(_2=student, _3=order, _4=number, _5=3, **texts(16, 'bubble'), _21=('I', voices), _22=1,
                  _27='CVGroup_' + name)


def voice(student, name, order, tab, *clips, visible=1):
    return record(_2=student, _3=5, _6=order, _7=visible, _8=tab, _10='CVGroup_' + name,
                  _14=[f'Audio/VOC_{clip[:2]}/{clip}' for clip in clips])


def ogg(number):
    """The smallest recording that the reader of media packs can find the end of."""
    return b'OggS\0\0' + bytes(20) + b'\1\1' + bytes([number]) + b'OggS\0\4' + bytes(20) + b'\1\1' + bytes([number])


class Recap(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out, self.root, self.work = folder / 'Assets', folder / 'game', folder / 'work'
        self.db = sqlite3.connect(':memory:')
        self.tables = {
            'Localize': [record(_1=key, **texts(2, name)) for name, key in LABELS.items()]
            + [record(_1=title_id('CVGroup_' + name), **texts(2, name)) for name in TITLES],
            'CharacterDialog': [
                dialog(7, 'Title', 10, (1,)), dialog(7, 'Hidden', 20, (1,), visible=0),
                dialog(7, 'Title', 30, (1,), released=2), dialog(7, 'Untitled', 40, (1,)), dialog(70, 'Title', 10, (1,))],
            'CharacterDialogEvent': [
                event(7, 820, 'Lobby_1', 5, (3,)), event(7, 810, 'Lobby_1', 20, (2,)), event(7, 810, 'Lobby_1', 21, (3,)),
                event(7, 810, 'Lobby_2', 30, ())],
            'CharacterDialogSubtitle': [
                subtitle(7, 'Title', '7_0010', 'title'), subtitle(7, 'Lobby_1', '810_0021', 'two'),
                subtitle(7, 'Lobby_1', '810_0020', 'one'), subtitle(7, 'Lobby_1', '820_0005', 'later')],
            'CharacterVoice': [
                voice(7, 'Growup_1', 20, NORMAL, 'JP_A/Grow', 'KR_A/Grow'),
                voice(7, 'Attack_2', 60, COMBAT, 'JP_A/Attack'), voice(300, 'Attack_1', 50, COMBAT, 'JP_A/Tank'),
                voice(7, 'Attack_1', 70, COMBAT, 'JP_A/Shout', visible=0), voice(70, 'Attack_1', 70, COMBAT, 'JP_A/Shout'),
                voice(8, 'Attack_1', 10, COMBAT, 'JP_A/Lost'), voice(8, 'Attack_1', 20, COMBAT, 'JP_A/Attack'),
                voice(9, 'Attack_2', 15, COMBAT, 'JP_A/Tank')],
            'CharacterVoiceSubtitle': [
                subtitle(7, 'Growup_1', '7_20', 'stronger'), subtitle(300, 'Attack_1', '300_50', 'boom'),
                subtitle(8, 'Attack_1', '8_10', 'go')],
            'VoiceRoomException': [record(_1=first * 100 + 1, _3=second * 100 + 1) for first, second in LINKS],
            'Voice': [record(_1=number, _2=number, _4=['Audio/VOC_JP/JP_A/' + name])
                      for number, name in ((1, 'Hi'), (2, 'One'), (3, 'Two'))],
        }
        for table, rows in self.tables.items():
            self.db.execute(f'CREATE TABLE {table}DBSchema (Bytes BLOB)')
            self.db.executemany(f'INSERT INTO {table}DBSchema VALUES (?)', ((row,) for row in rows))
        media = []
        for name, clips in (('JP_A', ('Attack', 'Grow', 'Hi', 'One', 'Shout', 'Tank', 'Two')), ('KR_A', ('Grow',))):
            path = Path(f'Audio/VOC_{name[:2]}/{name}')
            media += [(path / (clip + '.ogg'), 3, 1) for clip in clips]
            pack = self.root / 'GameData/MediaResources' / path.with_suffix('.molru')
            pack.parent.mkdir(parents=True)
            pack.write_bytes(bytes(53) + b''.join(ogg(number) for number in range(len(clips))) + bytes(4))
        for module, name, value in ((extract, 'work', self.work), (student_voices, 'out', self.out),
                                    (student_lines, 'out', self.out), (student_lines, 'root', self.root),
                                    (student_lines, 'catalog', lambda: iter(media))):
            self.enterContext(patch.object(module, name, value))

    def run_import(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            complete = student_voices.voice_recap(self.db, STUDENTS)
        return complete, output.getvalue()

    def recap(self):
        complete, output = self.run_import()
        self.assertTrue(complete, output)
        return json.loads((self.out / 'scenes/student-voices.json').read_text('utf8')), output

    def titles(self, catalog, student, tab):
        return [catalog['labels'][str(line['title'])]['en'].removesuffix(' en')
                for line in catalog['students'][student][tab]]

    def test_tabs_and_order(self):
        catalog, output = self.recap()
        self.assertEqual(self.titles(catalog, '7', 'Normal'), ['Title', 'Growup_1'])
        self.assertEqual(self.titles(catalog, '7', 'Event'), ['Lobby_1', 'Lobby_1'])
        self.assertEqual([line['event'] for line in catalog['students']['7']['Event']], [810, 820])
        self.assertEqual(catalog['ui'], LABELS)
        self.assertIn('10 lines for 3 students, voices 6 JP and 1 KR, 1 missing, 1 titles missing', output)

    def test_text_and_recordings(self):
        catalog, _ = self.recap()
        title, growth = catalog['students']['7']['Normal']
        self.assertEqual(title['parts'], [{'id': '7_0010', 'text': {lang: 'title ' + lang for lang in LANGUAGES}}])
        self.assertEqual(title['clips'], [{'jp': 'jp/1.ogg'}])
        self.assertEqual(set(growth['clips'][0]), {'jp', 'kr'})
        for path in growth['clips'][0].values():
            self.assertTrue((self.out / path).is_file())
        # A line with several recordings, whose subtitles belong to the same event.
        first = catalog['students']['7']['Event'][0]
        self.assertEqual([part['id'] for part in first['parts']], ['810_0020', '810_0021'])
        self.assertEqual(first['clips'], [{'jp': 'jp/2.ogg'}, {'jp': 'jp/3.ogg'}])

    def test_linked_voices(self):
        catalog, _ = self.recap()
        self.assertEqual(self.titles(catalog, '7', 'Combat'), ['Attack_1', 'Attack_2'])
        self.assertEqual(catalog['students']['7']['Combat'][0]['parts'][0]['id'], '300_50')
        # Both styles list the lines of both.
        self.assertEqual(self.titles(catalog, '8', 'Combat'), ['Attack_2', 'Attack_1'])
        self.assertEqual(catalog['students']['9'], catalog['students']['8'])

    def test_tables_for_translations(self):
        self.recap()
        for table in ('CharacterDialogSubtitle', 'CharacterVoiceSubtitle'):
            self.assertEqual(len(list(extract_rows(self.work / (table + '.bin')))), len(self.tables[table]))

    def test_unknown_build(self):
        self.db.execute('DROP TABLE CharacterVoiceDBSchema')
        with patch.object(student_voices.sqlcipher3, 'Error', sqlite3.Error):
            complete, output = self.run_import()
        self.assertFalse(complete)
        self.assertIn('Skipping the Voice Recap', output)


def extract_rows(path):
    data, position = path.read_bytes(), 0
    while position < len(data):
        size = int.from_bytes(data[position:position + 4], 'little')
        yield data[position + 4:position + 4 + size]
        position += 4 + size


if __name__ == '__main__':
    unittest.main()
