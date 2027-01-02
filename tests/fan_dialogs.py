"""Follow the lobby lines of Student Info through every pack format. Run python -B tests/fan_dialogs.py.

Only the C# compiler is replaced. Uses only temporary files.
"""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
import fan_dialogs
from fan_archives import NAMES, ROWS, flat, texts
from fan_references import Workspace
from fan_translations.files import load_index, write_json, write_table
import translation_packs as packs
from translation_source import build

INDEX = 'Reference/' + fan_dialogs.INDEX
LANGUAGES = ('ko', 'ja', 'th', 'zh-TW', 'en')
LOBBY, SECOND, CAFE = 7, 22, 0


def line(order, text, category=LOBBY, group=1, student=7, **changes):
    values = (changes.get(name, f'{text} {name}') for name in NAMES)
    return flat(30, {1: student, 2: student * 100 + 1, 3: order, 5: category, 10: group, **texts(16, *values)})


# Two rows share an order, as for a few students of the game. The second lobby repeats a line of the first.
GAME = (line(10, 'hello'), line(20, 'first part', group=2), line(20, 'second part', group=2),
        line(30, 'coffee', CAFE), line(40, 'hello', SECOND))


class Dialogs(Workspace):
    def setUp(self):
        super().setUp()
        self.game(*GAME)

    def game(self, *rows):
        """Everything but the cafe is in the popup."""
        self.extract({'CharacterDialog': rows})
        index = fan_dialogs.build(fan_dialogs.readable(enumerate(rows, 1)))
        write_json(Path('Assets/scenes/student-lines.json'), {'7': {'UILobby': [dict(parts=[
            dict(id=key, text=dict.fromkeys(LANGUAGES, 'official')) for key, (_, category, _) in index.items()
            if category != CAFE])]}})

    def shown(self, name):
        return json.loads((packs.CACHE / (name + '.json')).read_text('utf8'))['students']['lines']

    def native(self):
        folder = self.native_pack()
        write_table(folder / 'CharacterDialogExcel.toml', {
            '7-10-1': 'Hi', '7-20-1': 'One', '7-20-2': 'Two', '7-30-1': 'Cup', '7-40': 'Hey', '8-10-1': 'Who?'})
        return folder

    def test_native(self):
        self.native()
        self.start()
        self.assertEqual(self.shown('native'), {'7-10-1': 'Hi', '7-20-1': 'One', '7-20-2': 'Two', '7-40-1': 'Hey'})
        self.assertEqual(self.report('native')['summary']['compiled']['lines'], 4)
        self.assertNotIn('unmatchedLines', self.report('native'))
        self.assertEqual(self.start(), [])

    def test_changed_text_falls_back(self):
        self.native()
        self.start()
        # One language that stayed the same is enough.
        self.game(line(10, 'other', ja='hello ja'), line(20, 'new'), *GAME[2:])
        self.start()
        self.assertEqual(self.shown('native'), {'7-10-1': 'Hi', '7-20-2': 'Two', '7-40-1': 'Hey'})
        self.assertEqual(self.report('native')['unmatchedLines'], ['7-20-1'])

    def test_moved_rows(self):
        self.native()
        self.start()
        self.game(line(10, 'new'), line(20, 'hello'), line(30, 'first part', group=2), line(35, 'second part', group=2),
                  line(50, 'hello', SECOND))
        self.start()
        # The two lobbies say the same, but each translation stays in its own.
        self.assertEqual(self.shown('native'), {'7-20-1': 'Hi', '7-30-1': 'One', '7-35-1': 'Two', '7-50-1': 'Hey'})
        self.assertEqual(self.report('native')['movedLines'],
                         {'7-10-1': '7-20-1', '7-20-1': '7-30-1', '7-20-2': '7-35-1', '7-40-1': '7-50-1'})

    def test_repeated_text_is_not_moved(self):
        self.native()
        self.start()
        self.game(line(15, 'hello'), line(16, 'hello'), *GAME[1:])
        self.start()
        self.assertNotIn('Hi', self.shown('native').values())

    def test_older_libraries(self):
        folder = self.native()
        Path('.import/CharacterDialog.bin').unlink()
        self.start()
        self.assertEqual(self.shown('native'), {})
        self.assertFalse((folder / INDEX).exists())
        self.game(*GAME)
        self.assertEqual(self.start(), ['native'])
        self.assertEqual(len(self.shown('native')), 4)

    def mapped(self, lines):
        folder = self.msba_pack(self.excel_pack('zz'))
        write_table(folder / 'CharacterDialogExcel.toml', {key + '-Text': text for key, text in lines.items()})
        return folder

    def test_mapped_counts_rows_of_a_group(self):
        self.mapped({'701_7_1_0': 'Hi', '701_7_2_0': 'One', '701_7_2_1': 'Two', '701_0_1_0': 'Cup', '701_22_1_0': 'Hey'})
        self.start()
        self.assertEqual(self.shown('mapped'), {'7-10-1': 'Hi', '7-20-1': 'One', '7-20-2': 'Two', '7-40-1': 'Hey'})

    def test_mapped_group_of_another_size(self):
        folder = self.mapped({'701_7_1_0': 'Hi', '701_7_2_0': 'Two'})
        self.start()
        self.assertEqual(self.shown('mapped'), {'7-10-1': 'Hi'})
        self.assertEqual(self.report('mapped')['uncertainLines'], ['701_7_2_0'])
        self.assertEqual(set(load_index(folder / INDEX)), {'701_7_1_0'})

    def excel(self, *edited):
        ROWS['CharacterDialog'] = edited
        try:
            return self.excel_pack()
        finally:
            del ROWS['CharacterDialog']

    def test_replacement(self):
        # Its texts are numbered by row, so one that cannot be read still counts.
        folder = self.excel(b'\1', line(10, 'hello', en='Hi'), line(20, 'first part', group=2), line(40, 'x', en='Lost'))
        self.start()
        self.assertEqual(self.shown('excel'), {'7-10-1': 'Hi', '7-20-1': 'first part en'})
        self.assertEqual(self.report('excel')['unmatchedLines'], ['4'])
        index = load_index(folder / INDEX)
        self.assertNotIn('en', index['2'][2])
        # Packs installed before the popup had lines read their ZIP once.
        (folder / INDEX).unlink()
        archive = packs.ROOT / 'Imports/excel.zip'
        archive.rename('away.zip')
        self.start()
        self.assertEqual(self.shown('excel'), {})
        self.assertEqual(self.report('excel')['missingLineReference'], 'excel.zip')
        Path('away.zip').rename(archive)
        self.start()
        self.assertEqual(load_index(folder / INDEX), index)
        self.assertEqual(len(self.shown('excel')), 2)

    def test_both_kinds_of_archives(self):
        self.excel(*GAME)
        build(Path('.import'), Path('global.zip'))
        with packs.excel_replacement.zipfile.ZipFile('global.zip') as indexed, \
                packs.excel_replacement.zipfile.ZipFile(packs.ROOT / 'Imports/excel.zip') as raw:
            self.assertEqual(fan_dialogs.archive_index(indexed), fan_dialogs.archive_index(raw))

    def test_japanese_source(self):
        source = packs.IMPORTS / 'example'
        japanese = {'7-10-1': 'hello ja', '7-20-1': 'first part ja', '7-20-2': 'second part ja', '7-40-1': 'revised'}
        for branch, lines in (('TL-TEXT', {'7-10-1': 'Hi', '7-20-2': 'Two', '7-40-1': 'Hey', '7-99-1': 'not out'}),
                              ('TL-TEXT-ru', {'7-10': 'Hi', '7-20': 'Which?', '7-40': 'Hey'}),
                              ('RAW-TEXT-JP-Jp', japanese), ('RAW-TEXT-GL-En', {'7-40-1': 'hello en'})):
            write_table(source / branch / 'ScenarioScript/11000.toml', {'11000-2': 'Text'})
            write_table(source / branch / 'CharacterDialogExcel/7.toml', lines)
        self.start()
        self.assertEqual(self.shown('example'), {'7-10-1': 'Hi', '7-20-2': 'Two', '7-40-1': 'Hey'})
        # Older branches have no number, so a shared order is not clear.
        self.assertEqual(self.shown('example-ru'), {'7-10-1': 'Hi', '7-40-1': 'Hey'})

    def test_official_text_is_left_out(self):
        folder = self.native_pack()
        write_table(folder / 'CharacterDialogExcel.toml', {'7-10-1': 'official', '7-20-1': ' '})
        self.start()
        self.assertEqual(self.shown('native'), {})


if __name__ == '__main__':
    unittest.main()
