"""Run with python tests/previews.py. Builds its own pictures, no game files required."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
from PIL import Image
import previews


class PreviewTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder)
        for name in ('images', 'lobbies'):
            Path('Assets', name).mkdir(parents=True)
        self.still('one', 'red')
        self.still('two', 'blue')
        self.index('one', 'two')

    def still(self, name, color):
        Image.new('RGB', (1536, 864), color).save(f'Assets/images/{name}.webp')

    def index(self, *models):
        Path('Assets/lobbies/index.json').write_text(json.dumps([{'model': m} for m in models]))

    def made(self):
        return {path.name for path in previews.OUT.iterdir()}

    def test_writes_only_to_user_assets(self):
        before = sorted(Path('Assets').rglob('*'))
        previews.previews()
        self.assertEqual(self.made(), {'one.webp', 'two.webp'})
        self.assertEqual(sorted(Path('Assets').rglob('*')), before)
        with Image.open(previews.OUT/'one.webp') as picture:
            self.assertEqual(picture.size, (480, 270))

    def test_replaces_earlier_previews(self):
        previews.previews()
        target = previews.OUT/'one.webp'
        target.write_bytes(b'old')
        previews.previews()
        with Image.open(target) as picture:
            self.assertEqual(picture.size, (480, 270))

    def test_shows_what_the_lobby_shows(self):
        # Red outside the lobby's view, which is 2782 of 3268 units wide, and green inside.
        picture = Image.new('RGB', (1536, 864), 'red')
        picture.paste('lime', (114, 64, 1422, 800))
        picture.save('Assets/images/one.webp', lossless=True)
        previews.previews()
        with Image.open(previews.OUT/'one.webp') as picture:
            picture = picture.convert('RGB')
            for point in ((3, 3), (476, 3), (3, 266), (476, 266)):
                red, green, _ = picture.getpixel(point)
                self.assertTrue(green > 200 and red < 60, (point, red, green))

    def test_see_through_scene_is_black(self):
        Image.new('RGBA', (1536, 864), (255, 255, 255, 0)).save('Assets/images/one.webp')
        previews.previews()
        with Image.open(previews.OUT/'one.webp') as picture:
            self.assertEqual(picture.mode, 'RGB')
            self.assertLess(max(picture.getpixel((240, 135))), 10)

    def test_removed_lobby_and_missing_still(self):
        previews.previews()
        self.index('one', 'gone')
        previews.previews()
        self.assertEqual(self.made(), {'one.webp'})


if __name__ == '__main__':
    unittest.main()
