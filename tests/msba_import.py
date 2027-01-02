"""Offline MSBA fixtures. Run python -B tests/msba_import.py from the project root."""
import contextlib
import gzip
import json
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
import msba
from fan_translations.pack_files import read_menus, read_pack
from fan_translations.paths import PACKS, ROOT


class MSBA(unittest.TestCase):
    def setUp(self):
        workspace = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(contextlib.chdir(workspace))
        Path('.import').mkdir()
        for name in ('ScenarioScript', 'AcademyMessanger', 'LocalizeCharProfile'):
            Path('.import', name + '.bin').touch()
        self.base = ROOT / 'Imports/msba/Translation'
        self.base.mkdir(parents=True)
        self.data = {
            'ScenarioScript': {'11000_4': 'Раз\nДва', '11000_9': 'Пароль принят.'},
            'ScenarioCharacterName': {'4294967295': {'NameEN': 'Арона', 'NicknameEN': 'Клуб'}},
            'Localize': {'45': 'Название'},
            'LocalizeEtc': {'46': {'NameEn': 'Арис'}},
            'LocalizeCharProfile': {'1': {'WeaponDescEn': 'Описание'}},
        }
        with gzip.open(self.base / msba.GZIP, 'wt', encoding='utf8') as out:
            json.dump({k + 'ExcelTable': v for k, v in self.data.items()}, out)

    def test_compressed_and_reference(self):
        with zipfile.ZipFile('ref.zip', 'w') as out:
            out.writestr('source.json', json.dumps(dict(formatVersion=1, tables=[dict(name='ScenarioScript')])))
            out.writestr('Reference/0.jsonl', json.dumps(dict(group=11000, line=5, branch=0,
                         text={'ko': '원본', 'ja': '', 'en': 'Original', 'th': '', 'zh-TW': ''})))
        msba.install(self.base, reference=Path('ref.zip'))
        folder = PACKS / 'msba'
        pack = read_pack(folder)
        meta, groups = pack.settings, pack.groups
        self.assertEqual(meta['language'], 'ru')
        self.assertEqual(groups[11000], {5: 'Раз\nДва', 10: 'Пароль принят.'})
        self.assertEqual(read_menus(folder), {'speakers': {-1: 'Арона'}, 'clubs': {-1: 'Клуб'},
                                               'labels': {45: 'Название'}, 'names': {46: 'Арис'}})
        report = json.loads((folder / 'Reference/conversion.json').read_bytes())
        self.assertEqual(report['unresolved'], {'11000': [10]})
        profile = tomllib.loads((folder / 'LocalizeCharProfileExcel.toml').read_text('utf8'))
        self.assertEqual(profile['translation']['1-WeaponDesc'], 'Описание')

    def test_prefer_mapped_and_preserve_edits(self):
        mapped = self.base / 'Mapped'
        mapped.mkdir()
        file = mapped / 'ScenarioScript.json'
        file.write_text('{"11000_4":"edited"}')
        self.assertFalse(msba.discover())
        self.assertEqual(read_pack(PACKS / 'msba').groups, {11000: {5: 'edited'}})
        file.write_text('{"11000_4":"updated"}')
        self.assertFalse(msba.discover())
        self.assertEqual(read_pack(PACKS / 'msba').groups, {11000: {5: 'edited'}})
        with self.assertRaises(ValueError):
            msba.install(mapped)

    def test_folder_letter_case(self):
        mapped = ROOT / 'Imports/other/translation/mapped'
        mapped.mkdir(parents=True)
        (mapped / 'ScenarioScript.json').write_text('{"11000_4":"text"}')
        self.assertFalse(msba.discover())
        self.assertEqual(read_pack(PACKS / 'other').groups, {11000: {5: 'text'}})

    def test_invalid_input_not_published(self):
        mapped = self.base / 'Mapped'
        mapped.mkdir()
        (mapped / 'ScenarioScript.json').write_text('{"../bad":"bad"}')
        with self.assertRaises(ValueError):
            msba.install(mapped)
        self.assertFalse((PACKS / 'msba').exists())


if __name__ == '__main__':
    unittest.main()
