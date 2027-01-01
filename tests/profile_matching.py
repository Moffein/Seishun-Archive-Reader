"""Run with python -B tests/profile_matching.py from the repository root."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
import fan_momotalk as momo
import fan_profiles as profiles


class ProfileMatching(unittest.TestCase):
    def setUp(self):
        self.source = {'7-PersonalName': ['PersonalName', {'ja': 'J', 'ko': 'K'}]}
        self.current = {'9-PersonalName': self.source['7-PersonalName']}

    def resolve(self, live, extra=None):
        return profiles.match(self.source, self.source, self.current,
                              {'7': 'maid'}, live, extra or {})

    def test_move(self):
        self.assertEqual(self.resolve({'9': 'maid'}), {'7-PersonalName': '9-PersonalName'})

    def test_outfit_and_duplicate(self):
        self.assertFalse(self.resolve({'9': 'default'}))
        self.assertFalse(self.resolve({'9': 'maid', '11': 'maid'}))
        self.current['7-PersonalName'] = self.source['7-PersonalName']
        self.assertFalse(self.resolve({'7': 'default', '9': 'default'}))

    def test_occupied_destination(self):
        self.source['9-PersonalName'] = self.source['7-PersonalName']
        self.assertNotIn('7-PersonalName', self.resolve({'9': 'maid'}))

    def test_source_must_agree(self):
        self.source['7-PersonalName'] = ['PersonalName', {'ja': 'J'}]
        self.assertFalse(self.resolve({'9': 'maid'}))
        self.assertTrue(self.resolve({'9': 'maid'}, {'7-PersonalName': {'ko': 'K'}}))
        self.source['7-PersonalName'] = ['PersonalName', {'ja': 'other'}]
        self.assertFalse(self.resolve({'9': 'maid'}, {'7-PersonalName': {'ko': 'K'}}))

    def test_persistent_identity(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        edits = {'7-StatusMessage': 'Translated', '7-PersonalName': 'Name'}
        original = dict(self.source)
        original['7-StatusMessage'] = ['StatusMessage', {'ja': 'status'}]
        self.current['9-StatusMessage'] = ['StatusMessage', {'ja': 'status', 'ko': 'second'}]
        initial = {key.replace('9-', '7-'): row for key, row in self.current.items()}
        with patch.object(momo, 'read_edits', return_value=edits), \
                patch.object(momo, 'japanese_index', return_value=original), \
                patch.object(momo, 'installed', side_effect=[initial, self.current, self.current]), \
                patch.object(profiles, 'installed', side_effect=[{'7': 'maid'}, {'9': 'maid'}, {'9': 'default'}]):
            momo.overlays(folder, True, {})
            report = {}
            moved = momo.overlays(folder, True, report)
            self.assertEqual(moved['statuses'], {9: 'Translated'})
            self.assertEqual(moved['personal'], {9: 'Name'})
            self.assertEqual(len(report['movedProfiles']), 2)
            self.assertFalse(momo.overlays(folder, True, {})['statuses'])


if __name__ == '__main__':
    unittest.main()
