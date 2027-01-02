"""Follow the text of the Student Info popup through every pack format. Run python -B tests/fan_students.py.

Only the C# compiler is replaced. Uses only temporary files.
"""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
import fan_momotalk
from fan_archives import NAMES, ROWS, flat, texts
from fan_references import Workspace
from fan_translations.files import load_index, save_index, write_json, write_table
import translation_packs as packs

INDEX = 'Reference/' + fan_momotalk.INDEX
LANGUAGES = ('ko', 'ja', 'th', 'zh-TW', 'en')


def profile(number, **changes):
    """Every field holds its own name and language, or what `changes` gives for all languages."""
    row = {1: number, **texts(2, *NAMES), **texts(14, *NAMES, stride=4)}
    for field, start, stride in (('Club', 33, 1), ('Hobby', 78, 1), ('WeaponDesc', 84, 2), ('Height', 54, 1),
                                 ('ProfileIntroduction', 93, 1)):
        row.update(texts(start, *(changes.get(field, field) + ' ' + name for name in NAMES), stride=stride))
    return flat(102, row)


def official(field):
    return {language: f'{field} {name}' for language, name in zip(LANGUAGES, NAMES)}


class Students(Workspace):
    def setUp(self):
        super().setUp()
        self.game(profile(7), profile(70001))

    def game(self, *profiles, students=('7',)):
        self.extract({'LocalizeCharProfile': profiles})
        fields = ('Club', 'Hobby', 'WeaponDesc', 'Height', 'ProfileIntroduction')
        write_json(Path('Assets/scenes/students.json'), dict(
            students={number: dict(person=7, item=dict(id=46, name=dict(zip(LANGUAGES, NAMES)),
                                                       description=dict(zip(LANGUAGES, NAMES)))) for number in students},
            profiles={str(number): {field: official(field) for field in fields} for number in (*students, 70001)}))

    def shown(self, name):
        return json.loads((packs.CACHE / (name + '.json')).read_text('utf8'))['students']

    def native(self, **more):
        folder = self.native_pack(**more)
        write_table(folder / 'LocalizeCharProfileExcel.toml', {
            '7-Hobby': 'Naps', '7-ClubNameForGacha': 'Team', '7-WeaponDesc': 'Hobby en', '70001-ProfileIntroduction': 'Later',
            '7-CharHeight': 'Tall', '7-BirthDay': 'unknown field', '8-Hobby': 'nobody'})
        return folder

    def test_native(self):
        self.native()
        self.start()
        self.assertEqual(self.shown('native'), {
            'profiles': {'7': {'Hobby': 'Naps', 'Club': 'Team', 'WeaponDesc': 'Hobby en', 'Height': 'Tall'},
                         '70001': {'ProfileIntroduction': 'Later'}},
            'items': {'46': {'name': 'edit', 'description': 'edit'}}, 'lines': {}})
        self.assertEqual(self.report('native')['studentTexts'], 7)
        # A student who is not in the game is no mistake of the pack.
        self.assertNotIn('unmatchedProfiles', self.report('native'))

    def test_changed_text_falls_back(self):
        self.native()
        self.start()
        self.game(profile(7, Hobby='Something else'), profile(70001))
        self.start()
        self.assertEqual(set(self.shown('native')['profiles']['7']), {'Club', 'WeaponDesc', 'Height'})
        self.assertEqual(self.report('native')['unmatchedProfiles'], ['7-Hobby'])

    def test_texts_follow_a_moved_student(self):
        self.native()
        self.start()
        self.game(profile(9), profile(70001), students=('9',))
        self.extract({'Character': [flat(11, {1: 9, 2: 'Dev', 11: 46})]})
        self.start()
        self.assertEqual(self.shown('native')['profiles']['9']['Hobby'], 'Naps')

    def test_catalog_is_an_input(self):
        self.native()
        self.start()
        self.assertEqual(self.start(), [])
        Path('Assets/scenes/students.json').unlink()
        self.assertEqual(self.start(), ['native'])
        self.assertEqual(self.shown('native'), {'profiles': {}, 'items': {}, 'lines': {}})
        # The rewards of Valentine's Day do not depend on the popup.
        self.assertEqual(self.report('native')['valentineItems'], 1)

    def excel(self, **edits):
        rows = ROWS['LocalizeCharProfile']
        ROWS['LocalizeCharProfile'] = [flat(102, {
            1: 7, **texts(2, *NAMES), **texts(14, *NAMES, stride=4),
            **texts(78, *('Hobby ' + name for name in NAMES[:4]), edits.get('hobby', 'Hobby en')),
            **texts(33, *('Club ' + name for name in NAMES[:4]), edits.get('club', 'Club en'))})]
        try:
            return self.excel_pack()
        finally:
            ROWS['LocalizeCharProfile'] = rows

    def test_replacement_only_sends_changes(self):
        self.excel(hobby='Naps')
        self.start()
        self.assertEqual(self.shown('excel'), {'profiles': {'7': {'Hobby': 'Naps'}}, 'items': {}, 'lines': {}})

    def strip(self, folder):
        """An index from before Student Info only knows the status and the personal name."""
        index = load_index(folder / INDEX)
        old = {key: row for key, row in index.items() if key.partition('-')[2] not in fan_momotalk.STUDENT_FIELDS}
        save_index(folder / INDEX, old)
        return index, old

    def test_older_replacement_needs_its_zip_once(self):
        folder = self.excel(hobby='Naps')
        self.start()
        index, old = self.strip(folder)
        archive = packs.ROOT / 'Imports/excel.zip'
        archive.rename('away.zip')
        self.start()
        self.assertEqual(self.shown('excel')['profiles'], {})
        self.assertEqual(self.report('excel')['missingProfileReference'], 'excel.zip')
        self.assertEqual(load_index(folder / INDEX), old)
        Path('away.zip').rename(archive)
        self.start()
        self.assertEqual(self.shown('excel')['profiles'], {'7': {'Hobby': 'Naps'}})
        self.assertEqual(load_index(folder / INDEX), index)
        self.assertEqual(self.start(), [])

    def test_older_mapped_pack_starts_from_this_extract(self):
        folder = self.msba_pack(self.excel_pack('zz'))
        write_table(folder / 'LocalizeCharProfileExcel.toml', {'7-Hobby': 'Naps', '7-PersonalName': 'edit'})
        self.start()
        _, old = self.strip(folder)
        self.extract({'AcademyMessanger': [flat(17, {1: 5, 2: 6, 3: 7, 4: 2, **texts(13, *'abcde')})]})
        self.start()
        self.assertEqual(self.shown('mapped')['profiles'], {'7': {'Hobby': 'Naps'}})
        index = load_index(folder / INDEX)
        # What was saved earlier is still the evidence for messages.
        self.assertEqual({key: index[key] for key in old}, old)
        self.game(profile(7, Hobby='Something else'), profile(70001))
        self.start()
        self.assertEqual(self.shown('mapped')['profiles'], {})

    def test_japanese_source(self):
        source = packs.IMPORTS / 'example'
        for branch, hobby, height in (('TL-TEXT', 'Naps', 'Tall'), ('RAW-TEXT-JP-Jp', 'Hobby ja', 'other')):
            write_table(source / branch / 'ScenarioScript/11000.toml', {'11000-2': 'Text'})
            write_table(source / branch / 'LocalizeCharProfileExcel/7.toml', {'7-HobbyJp': hobby, '7-CharHeightJp': height})
        self.start()
        self.assertEqual(self.shown('example')['profiles'], {'7': {'Hobby': 'Naps'}})
        self.assertEqual(self.report('example')['unmatchedProfiles'], ['7-Height'])


if __name__ == '__main__':
    unittest.main()
