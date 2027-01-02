"""Follow the lines of the Voice Recap through every pack format. Run python -B tests/fan_subtitles.py.

Only the C# compiler is replaced. Uses only temporary files.
"""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
import fan_subtitles
from fan_archives import NAMES, ROWS, flat, texts
from fan_references import Workspace
from fan_translations.files import load_index, write_json, write_table
import translation_packs as packs
from translation_source import build

INDEX = 'Reference/' + fan_subtitles.INDEX
DIALOG, VOICE = 'CharacterDialogSubtitle', 'CharacterVoiceSubtitle'
LANGUAGES = ('ko', 'ja', 'th', 'zh-TW', 'en')


def line(key, group, text, student=7, **changes):
    values = (changes.get(name, f'{text} {name}') for name in NAMES)
    return flat(11, {1: 'CVGroup_' + group, 2: student, 3: key, **texts(7, *values)})


DIALOGS = (line('7_0010', 'Title', 'hello'), line('7_0020', 'Cafe', 'first part'), line('7_0030', 'Cafe', 'second part'),
           line('7_0040', 'Elsewhere', 'shop'), line('816_0010', 'Event', 'party'))
VOICES = line('7_10', 'Attack', 'go'), line('7_20', 'Win', '!?')


class Subtitles(Workspace):
    def setUp(self):
        super().setUp()
        self.game(DIALOGS, VOICES)

    def game(self, dialogs, voices):
        """Everything but the shop is in the recap."""
        self.extract({DIALOG: dialogs, VOICE: voices})
        ids = [key for table in (DIALOG, VOICE) for key, _ in fan_subtitles.installed(table).values() if key != '7_0040']
        write_json(Path('Assets/scenes/student-voices.json'), dict(ui={}, labels={}, students={'7': {'Normal': [dict(
            title=1, clips=[], parts=[*(dict(id=key, text=dict.fromkeys(LANGUAGES, 'official')) for key in ids),
                                      dict(text={})])]}}))

    def shown(self, name):
        return json.loads((packs.CACHE / (name + '.json')).read_text('utf8'))['students']['lines']

    def native(self):
        folder = self.native_pack()
        write_table(folder / (DIALOG + 'Excel.toml'), {'7_0010': 'Hi', '7_0030': 'Two', '7_0040': 'Shop', '816_0010': 'Yay',
                                                       '8_0010': 'Who?'})
        write_table(folder / (VOICE + 'Excel.toml'), {'7_10': 'Forward', '7_20': 'official'})
        return folder

    def test_native(self):
        self.native()
        self.start()
        self.assertEqual(self.shown('native'), {'7_0010': 'Hi', '7_0030': 'Two', '816_0010': 'Yay', '7_10': 'Forward'})
        compiled = self.report('native')['summary']['compiled']
        self.assertEqual((compiled['recap'], compiled['lines']), (4, 0))
        self.assertNotIn('unmatchedRecap', self.report('native'))
        self.assertEqual(self.start(), [])

    def test_changed_text_falls_back(self):
        self.native()
        self.start()
        # Only the first change is one of layout.
        self.game([line('7_0010', 'Title', 'new', ja='hello…\nja。'), DIALOGS[1], line('7_0030', 'Cafe', 'new'), *DIALOGS[3:]],
                  VOICES)
        self.start()
        self.assertEqual(self.shown('native'), {'7_0010': 'Hi', '816_0010': 'Yay', '7_10': 'Forward'})
        self.assertEqual(self.report('native')['unmatchedRecap'], ['7_0030'])
        self.assertEqual(self.report('native')['summary']['unmatched']['recap'], 1)

    def test_new_lines_join_the_references(self):
        folder = self.native()
        self.start()
        old = load_index(folder / INDEX)
        self.game([*DIALOGS, line('8_0010', 'Title', 'nobody', student=8)], VOICES)
        self.start()
        self.assertEqual(self.shown('native')['8_0010'], 'Who?')
        index = load_index(folder / INDEX)
        del index[DIALOG]['8_0010']
        self.assertEqual(index, old)

    def test_older_libraries(self):
        folder = self.native()
        for table in (DIALOG, VOICE):
            Path('.import', table + '.bin').unlink()
        Path('Assets/scenes/student-voices.json').unlink()
        self.start()
        self.assertEqual(self.shown('native'), {})
        self.assertFalse((folder / INDEX).exists())
        self.game(DIALOGS, VOICES)
        self.assertEqual(self.start(), ['native'])
        self.assertEqual(len(self.shown('native')), 4)

    def test_mapped(self):
        folder = self.msba_pack(self.excel_pack('zz'))
        write_table(folder / (DIALOG + 'Excel.toml'), {'7_0020-Text': 'One'})
        write_table(folder / (VOICE + 'Excel.toml'), {'7_20-Text': 'Won'})
        self.start()
        self.assertEqual(self.shown('mapped'), {'7_0020': 'One', '7_20': 'Won'})

    def excel(self, dialogs, voices):
        ROWS.update({DIALOG: dialogs, VOICE: voices})
        try:
            return self.excel_pack()
        finally:
            del ROWS[DIALOG], ROWS[VOICE]

    def test_replacement(self):
        # Both tables have a row with the same number, and a row that cannot be read still counts.
        folder = self.excel((b'\1', line('7_0010', 'Title', 'hello', en='Hi'), line('7_0020', 'Cafe', 'x', en='Lost')),
                            (b'\1', line('7_10', 'Attack', 'go', en='Forward')))
        self.start()
        self.assertEqual(self.shown('excel'), {'7_0010': 'Hi', '7_10': 'Forward'})
        self.assertEqual(self.report('excel')['unmatchedRecap'], ['3'])
        index = load_index(folder / INDEX)
        self.assertNotIn('en', index[DIALOG]['2'][1])
        # Packs installed before the popup had the recap read their ZIP once.
        (folder / INDEX).unlink()
        archive = packs.ROOT / 'Imports/excel.zip'
        archive.rename('away.zip')
        self.start()
        self.assertEqual(self.shown('excel'), {})
        self.assertEqual(self.report('excel')['missingRecapReference'], 'excel.zip')
        Path('away.zip').rename(archive)
        self.start()
        self.assertEqual(load_index(folder / INDEX), index)
        self.assertEqual(len(self.shown('excel')), 2)

    def test_both_kinds_of_archives(self):
        self.excel(DIALOGS, VOICES)
        build(Path('.import'), Path('global.zip'))
        with packs.excel_replacement.zipfile.ZipFile('global.zip') as indexed, \
                packs.excel_replacement.zipfile.ZipFile(packs.ROOT / 'Imports/excel.zip') as raw:
            index = fan_subtitles.archive_index(raw)
            self.assertEqual(set(index), {DIALOG, VOICE})
            self.assertEqual(fan_subtitles.archive_index(indexed), index)

    def test_japanese_source(self):
        source = packs.IMPORTS / 'example'
        title, first, second = ('7-CVGroup_' + name for name in ('Title-1', 'Cafe-1', 'Cafe-2'))
        for branch, dialogs, voices in (
                ('TL-TEXT', {title: 'Hi', first: 'One', second: 'Two', '8-CVGroup_Title-1': 'not out'},
                 {'7-CVGroup_Attack-1': 'Forward', '7-CVGroup_Win-1': 'no source'}),
                ('RAW-TEXT-JP-Jp', {title: 'hello（よみ）、\nja', first: 'revised', second: 'revised'},
                 {'7-CVGroup_Attack-1': 'go ja'}),
                ('RAW-TEXT-GL-En', {second: 'second part en'}, {})):
            write_table(source / branch / 'ScenarioScript/11000.toml', {'11000-2': 'Text'})
            write_table(source / branch / (DIALOG + 'Excel/7.toml'), dialogs)
            write_table(source / branch / (VOICE + 'Excel/7.toml'), voices)
        self.start()
        self.assertEqual(self.shown('example'), {'7_0010': 'Hi', '7_0030': 'Two', '7_10': 'Forward'})
        self.assertEqual(self.report('example')['unmatchedRecap'], [first])


if __name__ == '__main__':
    unittest.main()
