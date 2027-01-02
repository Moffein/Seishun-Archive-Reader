"""Run with python -B tests/english_profile_references.py."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
import fan_momotalk as momo


class EnglishProfiles(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.pack = self.base / 'pack'
        self.refs = self.pack / 'Reference'
        self.target = self.refs / 'momo-english.json'
        self.en = self.base / 'RAW-TEXT-GL-En'
        for root in (self.refs / 'TL-TEXT', self.base / 'RAW-TEXT-JP-Jp'):
            self.profile(root, '7-PersonalNameJp="JP"\n7-StatusMessageJp="Status"\n7-WeaponDescJp="Info"')
        momo.save_reference(self.base, self.pack, 'japanese')

    def profile(self, root, text):
        folder = root / momo.PROFILE
        folder.mkdir(parents=True, exist_ok=True)
        (folder / '7.toml').write_text('[translation]\n' + text, encoding='utf8')

    def save(self):
        momo.save_reference(self.base, self.pack, 'english')

    def test_optional_and_fresh(self):
        self.save()
        self.assertFalse(self.target.exists())
        self.profile(self.en, '7-PersonalNameEn="EN"\n7-StatusMessageEn="  "\n7-WeaponDescEn="Details"')
        self.save()
        index = momo.japanese_index(self.refs)
        self.assertEqual(index['7-PersonalName'][1], {'ja': momo.fingerprint('JP'), 'en': momo.fingerprint('EN')})
        self.assertEqual(set(index['7-StatusMessage'][1]), {'ja'})
        self.assertEqual(index['7-WeaponDesc'][1], {'ja': momo.fingerprint('Info'), 'en': momo.fingerprint('Details')})
        self.assertEqual(json.loads(self.target.read_bytes())[momo.PROFILE]['7-WeaponDescJp'], 'Details')

    def test_upgrade(self):
        old = {momo.CHAT: {'7-1': 'saved'}, momo.PROFILE: {'7-PersonalNameJp': 'original'}}
        self.target.write_text(json.dumps(old))
        self.profile(self.en, '7-PersonalNameEn="new"\n7-StatusMessageEn="hello"')
        self.save()
        result = json.loads(self.target.read_bytes())
        self.assertEqual(result[momo.CHAT], old[momo.CHAT])
        self.assertEqual(result[momo.PROFILE], {'7-PersonalNameJp': 'original', '7-StatusMessageJp': 'hello'})
        self.profile(self.en, 'invalid toml')
        self.save()
        self.assertEqual(json.loads(self.target.read_bytes()), result)


if __name__ == '__main__':
    unittest.main()
