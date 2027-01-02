"""Run with python tests/scene_layers.py. Uses made-up rig names, no game files required."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
from live2d import SCENE
from live2d_voices import background


class SceneLayerTests(unittest.TestCase):
    def test_every_spelling_of_a_background(self):
        for name in ('student_bg', 'student_home_background', 'studentbg_home'):
            self.assertRegex(name, SCENE)
            self.assertEqual(background('student_home', {'student_home', name}), name)

    def test_lobby_without_one(self):
        rigs = {'student_home', 'other_bg', 'other_home', 'sc100_01', 'studentbg_home'}
        self.assertEqual(background('other_home', rigs), 'other_bg')
        self.assertIsNone(background('studentbg_home', rigs))
        self.assertIsNone(background('sc100_01', rigs))


if __name__ == '__main__':
    unittest.main()
