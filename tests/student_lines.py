"""Run with python tests/student_lines.py. Builds its own tables and recordings, no game files required."""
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
from flatbuffer import rows
import student_lines
from table_rows import record

LANGUAGES = ('ko', 'ja', 'th', 'zh-TW', 'en')
LOBBY, SECOND, CAFE = 4, 9, 6  # Numbers of the categories in this build.
ENTER, IDLE = 2, 1
STUDENTS = {7: dict(person=7), 8: dict(person=8, style='a'), 9: dict(person=8, style='b')}


def row(student, category, condition, group, text, order=1, voice=(), step=3, named=True, **more):
    name = {LOBBY: 'UILobby', SECOND: 'UILobby2', CAFE: 'Cafe'}[category]
    return record(_1=student, _3=order, _4=step, _5=category, _6=condition, _10=group, _15=more.pop('face', '01'),
                  **{f'_{16 + i}': f'{text} {language}' for i, language in enumerate(LANGUAGES)}, _21=('I', voice),
                  _29=f"CVGroup_{name}_{'Enter' if condition == ENTER else 'Idle'}{group}" if named else '', **more)


def ogg(number):
    """The smallest recording that the reader of media packs can find the end of."""
    return b'OggS\0\0' + bytes(20) + b'\1\1' + bytes([number]) + b'OggS\0\4' + bytes(20) + b'\1\1' + bytes([number])


class Lines(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out, self.root = folder / 'Assets', folder / 'game'
        self.db = sqlite3.connect(':memory:')
        for table in ('CharacterDialog', 'Voice'):
            self.db.execute(f'CREATE TABLE {table}DBSchema (Bytes BLOB)')
        self.add('CharacterDialog',
                 row(7, LOBBY, ENTER, 1, 'hello', voice=(4000000001,)),
                 row(7, LOBBY, IDLE, 1, 'second part', order=20, face='03', _13=1200, _14=1300),
                 row(7, LOBBY, IDLE, 1, 'first part', order=10, voice=(2,), _11=1, _12='Jump', _13=2200, _14=0),
                 row(7, LOBBY, ENTER, 100, 'yours'), row(7, LOBBY, IDLE, 200, 'mine', named=False),
                 row(7, LOBBY, ENTER, 400, 'winter', voice=(3,), _8='12/24', _9='12/25'),
                 row(7, LOBBY, IDLE, 2, 'not out', step=2), row(7, CAFE, IDLE, 1, 'coffee'), row(70, LOBBY, IDLE, 1, 'npc'),
                 row(8, LOBBY, IDLE, 1, 'style one'), row(8, SECOND, IDLE, 1, 'style two', face='S2_05'))
        paths = lambda *names: [f'Audio/VOC_{name[:2]}/{name}' for name in names]
        self.add('Voice', record(_1=1, _2=4000000001, _4=paths('JP_A/Hi', 'KR_A/Hi')),
                 record(_1=2, _2=2, _4=paths('JP_A/Long')), record(_1=3, _2=3, _4=paths('JP_A/Lost')),
                 record(_1=4, _2=5, _4=paths('JP_A/Battle')))
        self.media = []
        for name, clips in (('JP_A', ('Battle', 'HI', 'Long')), ('KR_A', ('Hi',))):
            media = Path(f'Audio/VOC_{name[:2]}/{name}')
            self.media += [(media / (clip + '.ogg'), 3, 1) for clip in clips]
            data = bytes(53) + b''.join(ogg(number) for number in range(len(clips)))
            pack = self.root / 'GameData/MediaResources' / media.with_suffix('.molru')
            pack.parent.mkdir(parents=True)
            pack.write_bytes(data + (0).to_bytes(4, 'little'))
        self.enterContext(patch.object(extract, 'work', folder / 'work'))
        self.work = folder / 'work'
        for name, value in (('out', self.out), ('root', self.root), ('catalog', lambda: iter(self.media))):
            self.enterContext(patch.object(student_lines, name, value))

    def add(self, table, *rows):
        self.db.executemany(f'INSERT INTO {table}DBSchema VALUES (?)', ((data,) for data in rows))

    def run_import(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            complete = student_lines.lobby_lines(self.db, STUDENTS)
        return complete, output.getvalue()

    def lines(self):
        complete, output = self.run_import()
        self.assertTrue(complete, output)
        return json.loads((self.out / 'scenes/student-lines.json').read_text('utf8')), output

    def test_lines(self):
        lines, output = self.lines()
        self.assertEqual(set(lines), {'7', '8', '9'})
        found = {line['parts'][0]['text']['en']: line for line in lines['7']['UILobby']}
        # Cafe lines, unreleased lines and other characters are left out.
        self.assertEqual(set(found), {'hello en', 'first part en', 'yours en', 'mine en', 'winter en'})
        self.assertEqual(found['hello en'], {'parts': [{
            'id': '7-1-1', 'text': {language: 'hello ' + language for language in LANGUAGES}, 'face': '01',
            'voices': {'jp': 'jp/4000000001.ogg', 'kr': 'kr/4000000001.ogg'}}]})
        first, second = found['first part en']['parts']
        self.assertEqual((first['motion'], first['thought'], first['time'], first['voices']),
                         ('jump', True, [2200, 0], {'jp': 'jp/2.ogg'}))
        self.assertEqual((second['text']['ja'], second['face'], second['time']), ('second part ja', '03', [1200, 1300]))
        self.assertEqual((found['yours en']['birthday'], found['mine en']['birthday']), ('player', 'student'))
        self.assertEqual(found['winter en']['days'], ['12/24', '12/25'])
        # A recording that is not in this build leaves the text.
        self.assertNotIn('voices', found['winter en']['parts'][0])
        self.assertIn('7 for 3 students, voices 2 JP and 1 KR, 1 missing, 1 thoughts', output)

    def test_ids(self):
        """Fan translations name the rows of the whole table, of which the popup shows some."""
        lines, _ = self.lines()
        ids = [part['id'] for lobbies in lines.values() for group in lobbies.values() for line in group
               for part in line['parts']]
        self.assertEqual(len(set(ids)), len(ids))
        table = [(row.uint32(1), row.int64(3), row.text(20)) for row in rows(self.work / 'CharacterDialog.bin')]
        for lobbies in lines.values():
            for line in (line for group in lobbies.values() for line in group):
                for part in line['parts']:
                    student, order, number = map(int, part['id'].split('-'))
                    same = [text for *key, text in table if key == [student, order]]
                    self.assertEqual(same[number - 1], part['text']['en'])

    def test_recordings(self):
        self.lines()
        self.assertEqual({path.relative_to(self.out).as_posix(): path.read_bytes() for path in self.out.rglob('*.ogg')},
                         {'jp/4000000001.ogg': ogg(1), 'jp/2.ogg': ogg(2), 'kr/4000000001.ogg': ogg(0)})

    def test_second_style_speaks_the_second_lobby(self):
        lines, _ = self.lines()
        self.assertEqual(list(lines['8']), ['UILobby'])
        part, = lines['9']['UILobby'][0]['parts']
        self.assertEqual((part['text']['en'], part['face']), ('style two en', '05'))

    def test_other_builds_are_skipped(self):
        for change in ('DELETE FROM CharacterDialogDBSchema', 'DROP TABLE VoiceDBSchema'):
            with self.subTest(change):
                self.db.execute('SAVEPOINT build')
                self.db.execute(change)
                complete, output = self.run_import()
                self.db.execute('ROLLBACK TO build')
                self.assertFalse(complete)
                self.assertIn('Skipping the lobby lines', output)
                self.assertFalse((self.out / 'scenes/student-lines.json').exists())


if __name__ == '__main__':
    with patch.object(student_lines.sqlcipher3, 'Error', sqlite3.Error):
        unittest.main()
