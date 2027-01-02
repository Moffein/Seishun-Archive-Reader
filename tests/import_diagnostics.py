"""Run with python -B tests/import_diagnostics.py."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
from fan_diagnostics import display, summarize


class Diagnostics(unittest.TestCase):
    def summary(self, **extra):
        return summarize(dict(compiledText=7, compiledMessages=2, compiledEntries=3,
                              compiledLabels=4, valentineItems=1, studentTexts=5, lobbyLines=6, recapLines=8, **extra))

    def test_unavailable_is_separate(self):
        summary = self.summary(absentGroups={'a': 8, 'b': 12}, absentMessages=['x'],
                               unmatchedMessages=['x', 'y'], unresolved={'g': [1, 2]},
                               rejectedLabels={'Reply': 9}, rejected={'g': [3]})
        self.assertEqual(summary['unavailable'], dict(groups=2, rows=20, messages=1))
        self.assertEqual(summary['unmatched'], dict(story=2, messages=1))
        self.assertEqual(summary['rejected'], dict(story=1, templates=1))

    def test_adapted_choices(self):
        summary = self.summary(adaptedChoices={'10': [1, 2], '11': [5]})
        self.assertEqual(summary['remapped'], {'adaptedChoices': 3})
        self.assertFalse(summary['rejected'])

    def test_changed_ids(self):
        summary = self.summary(movedProfiles={'1': '2'}, movedNames={'clubs': {'3': 4}},
                               movedLabels={'5': 6}, movedRows={'g': {'7': 8}},
                               movedItems={'names': {'9': 10}}, movedMessages={'11': '12'})
        self.assertEqual(summary['remapped'], dict(profiles=1, names=1, labels=1,
                                                   story=1, itemFields=1, messages=1))

    def test_archive_hint_once(self):
        summary = self.summary(missingLabelReference='pack.zip', missingItemReference='pack.zip')
        output = StringIO()
        with redirect_stdout(output):
            display('pack', summary)
        self.assertEqual(output.getvalue().count('pack.zip'), 1)
        self.assertIn('Cache/Reports/pack.json', output.getvalue())
        self.assertNotIn('Rejected', output.getvalue())


if __name__ == '__main__':
    unittest.main()
