"""Keep the packs independent of each other. Run python -B tests/fan_compiling.py.

Only the C# compiler is replaced. Uses only temporary files.
"""
from collections import Counter
from copy import deepcopy
import io
from contextlib import redirect_stderr, redirect_stdout
import json
import re
import subprocess
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from fan_archives import ROWS, flat
from fan_imports import IMPORT, names
from fan_references import SCENARIO, Workspace
import fan_cache
import fan_compiler
from fan_translations.files import save_index, write_json
from fan_translations.pack_files import read_pack
from fan_translations.paths import IMPORTS
import translation_packs as packs

# Valid JSON with the wrong structure, as left by a hand edit or another tool.
MALFORMED = {
    'manifest.json': [[], {'formatVersion': 1}],
    'Reference/groups.json': [[]],
    f'Reference/{SCENARIO}': [{'11000': 5}, {'11000': [[1]]}, {'11000': None}],
    'Reference/labels-v1.json.gz': [{'45': 5}],
    'Reference/items-v1.json.gz': [{'names': 5}],
    'Reference/names-v1.json.gz': [{'speakers': 5}, {'other': {}}],
    'Reference/momotalk-v1.json.gz': [{'7-5-6': 5}],
    'Reference/profile-owners-v1.json.gz': [{'owners': 5, 'extra': 5}, {'other': {}}],
}


class Compiling(Workspace):
    launch = 0

    def check_isolated(self, bad, good):
        """The bad pack fails and keeps its cache. The good one still refreshes."""
        before = (packs.CACHE / (bad + '.json')).read_bytes()
        self.launch += 1
        (packs.PACKS / good / 'note.txt').write_text('x' * self.launch)
        self.assertIn(good, self.start(code=1))
        self.assertIn(bad + ':', self.errors)
        self.assertNotIn(good + ':', self.errors)
        self.assertEqual((packs.CACHE / (bad + '.json')).read_bytes(), before)
        # Without a record, the next launch tries the bad pack again.
        state = json.loads((packs.CACHE / '.startup').read_text())
        self.assertNotIn(bad, state)
        self.assertIn(good, state)

    def test_malformed_files(self):
        folder = self.native_pack('a')
        self.native_pack('b')
        self.start()
        for name, values in MALFORMED.items():
            path = folder / name
            original = path.read_bytes()
            for value in values:
                with self.subTest(name, value=value):
                    (save_index if name.endswith('.gz') else write_json)(path, value)
                    self.check_isolated('a', 'b')
            path.write_bytes(original)
        self.assertEqual(self.start(), ['a'])

    def test_malformed_conversion_report(self):
        excel = self.excel_pack('zz')
        folder = self.msba_pack(excel)
        self.start()
        for value in ([], {'unresolved': []}, {'unresolved': {'11000': 5}}, {'unresolved': {'x': [1]}}):
            with self.subTest(value=value):
                write_json(folder / 'Reference/conversion.json', value)
                self.check_isolated('mapped', 'zz')

    def test_viewer_failures(self):
        folder = self.native_pack('a')
        self.native_pack('b')
        self.start()
        saved = self.files(folder)
        answers = [subprocess.CalledProcessError(1, 'viewer'), FileNotFoundError('dotnet'), [], {}, {'scenes': []},
                   {'scenes': {'1': {}}}, {'scenes': {}, 'chats': {'t1': None}}, {'scenes': {}, 'labels': []}]
        for number, answer in enumerate(answers):
            with self.subTest(answer=answer):
                self.answers['a'] = answer
                (folder / 'note.txt').write_text('x' * number)
                self.check_isolated('a', 'b')
                if not isinstance(answer, Exception):
                    self.assertIn('a: The viewer returned an invalid translation', self.errors)
                # Nothing may be saved for a pack that did not compile.
                (folder / 'note.txt').unlink()
                self.assertEqual(self.files(folder), saved)

    def files(self, folder):
        return {path.name: path.read_bytes() for path in folder.rglob('*') if path.is_file()}

    def test_a_format_that_cannot_be_searched(self):
        self.native_pack('a')
        for module in (packs.excel_replacement, packs.decagrammaton, packs.msba):
            with self.subTest(module.__name__), patch.object(module, 'discover', side_effect=RuntimeError('bug')):
                (packs.PACKS / 'a/note.txt').write_text(module.__name__)
                self.assertEqual(self.start(code=1), ['a'])
                self.assertIn('RuntimeError: bug', self.errors)

    def test_event_headings(self):
        path = self.native_pack() / 'EventHeadings.toml'
        cache = packs.CACHE / 'native.json'
        path.write_text('[translation]\n"Like No Tomorrow" = "Band"\nEndings = "Finales"')
        self.assertEqual(self.start(), ['native'])
        self.assertEqual(json.loads(cache.read_text('utf8'))['labels'],
                         {'Like No Tomorrow': 'Band', 'Endings': 'Finales'})
        self.assertEqual(self.start(), [])
        path.write_text('[translation]\nReply = "Invalid"')
        self.start(code=1)
        self.assertIn('Unknown EventHeadings.toml key', self.errors)
        self.assertEqual(json.loads(cache.read_text('utf8'))['labels']['Endings'], 'Finales')
        path.unlink()
        self.assertEqual(self.start(), ['native'])
        self.assertFalse(json.loads(cache.read_text('utf8')).get('labels'))

    def test_changed_source_is_compiled_once(self):
        source = IMPORTS / 'mod/ExcelDB.db'
        source.parent.mkdir(parents=True)
        self.write_database(source, ROWS)
        self.answers['mod'] = dict(scenes={'11000': {'lines': {'0': {'text': 'old'}}}})
        self.assertEqual(self.start(), ['mod'])
        self.assertEqual(self.start(), [])
        headings = packs.PACKS / 'mod/EventHeadings.toml'
        headings.write_text('[translation]\nEndings = "Finales"')
        self.assertEqual(self.start(), ['mod'])
        source.unlink()
        self.write_database(source, dict(ROWS, Localize=[flat(6, {1: 45, 2: 'ko', 6: 'a longer edit'})]))
        # An update without playable text is refused, and tried again next time.
        self.answers['mod'] = dict(scenes={})
        self.assertEqual(self.start(code=1), ['mod'])
        self.assertIn('no playable text', self.errors)
        self.answers['mod'] = dict(scenes={'11000': {'lines': {'0': {'text': 'new'}}}})
        self.assertEqual(self.start(), ['mod'], 'A published update must not compile again')
        self.assertEqual(self.requests['mod']['labels'], {'45': 'a longer edit'})
        self.assertIn('"new"', (packs.CACHE / 'mod.json').read_text('utf8'))
        self.assertTrue(headings.exists())
        self.assertEqual(json.loads((packs.CACHE / 'mod.json').read_text('utf8'))['labels']['Endings'], 'Finales')
        self.assertEqual(self.start(), [])

    def test_interrupt_is_not_swallowed(self):
        self.native_pack('a')
        with patch.object(packs, 'compile_pack', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt), \
                patch('sys.argv', ['import']), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            packs.main()

    def test_matching_leaves_the_pack_alone(self):
        folders = self.native_pack(), self.excel_pack()
        self.start()
        # Move the translated line, so the matchers have something to rewrite.
        self.extract({'ScenarioScript': [flat(13, {1: 11000, 9: '#wait;1'}), *ROWS['ScenarioScript']]})
        for folder in folders:
            with self.subTest(folder.name):
                pack = read_pack(folder)
                before = deepcopy((pack.manifest, pack.settings, pack.groups, pack.menus))
                self.assertIn('descriptions', pack.menus)
                with redirect_stdout(io.StringIO()):
                    matched = fan_compiler.match_pack(pack, dict(matched=Counter(), unresolved={}))
                self.assertEqual((pack.manifest, pack.settings, pack.groups, pack.menus), before)
                self.assertNotIn('descriptions', matched.menus)
                self.assertEqual(matched.groups, {11000: {3: pack.groups[11000][2]}})

    def test_cache_and_report(self):
        self.excel_pack()
        self.answers['excel'] = dict(
            scenes={'11000': {'digest': 'D', 'lines': {'0': {'text': 'en'}, '1': {'name': 'N'}}}},
            chats={'t7': {'digest': 'D', 'lines': {'0': {'text': 'en'}}}}, entries={'s1': {}}, labels={'A': 'en'},
            rejected={'11000': [2]}, rejectedMessages=['7-5-6'], rejectedLabels={'B': 1})
        self.start()
        cache = json.loads((packs.CACHE / 'excel.json').read_text('utf8'))
        self.assertEqual(set(cache), {'id', 'name', 'language', 'fallback', 'importFolder', 'items', 'students',
                                      'librarySignature', 'scenes', 'chats', 'entries', 'labels'})
        report = self.report('excel')
        self.assertEqual(set(report), {
            'summary', 'matched', 'unresolved', 'rawOnly', 'conflicts', 'excludedMenu', 'unmatchedMessages',
            'rejectedMessages', 'compiledMessages', 'rejected', 'compiledText', 'valentineItems', 'studentTexts',
            'lobbyLines', 'recapLines', 'compiledEntries', 'compiledLabels', 'rejectedLabels'})
        self.assertEqual(report['summary']['compiled'], dict(story=1, messages=1, entries=1, labels=1, items=1, students=0,
                                                             lines=0, recap=0))
        self.assertEqual(report['summary']['rejected'], dict(story=1, messages=1, templates=1))

    def test_code_changes_rebuild_every_pack(self):
        """Every module that takes part in compiling must be in the startup check."""
        files = {'.'.join(p.relative_to(IMPORT).with_suffix('').parts): p
                 for p in (*IMPORT.glob('*.py'), *IMPORT.glob('fan_translations/*.py'))}
        needed, queue = set(), ['fan_compiler']
        while queue:
            name = queue.pop()
            if name in needed or name not in files:
                continue
            needed.add(name)
            queue.extend(names(files[name]))
        tracked = {path.name for path in fan_cache.game_files()}
        self.assertLessEqual({files[name].name for name in needed}, tracked)

    def test_viewer_code_is_tracked(self):
        """Files left out of the compiler version must not be used by the compiler."""
        viewer = IMPORT.parent / 'viewer'
        project = ElementTree.parse(viewer / 'StoryViewer.csproj').find('.//FanCompilerSource')
        self.assertEqual(project.get('Include'), '*.cs;StoryViewer.csproj')
        excluded = set(project.get('Exclude').split(';'))
        sources = {path.name: path.read_text('utf-8-sig') for path in viewer.glob('*.cs')}
        self.assertLessEqual(excluded, set(sources))
        types = {name: excluded_name for excluded_name in excluded for name in re.findall(
            r'(?m)^\w.*\b(?:class|struct|record|enum|interface)\s+([A-Z]\w*)', sources[excluded_name])}
        self.assertIn('Portrait', types)
        for name in set(sources) - excluded:
            used = types.keys() & set(re.findall(r'\w+', re.sub(r'//.*|"[^"\n]*"', '', sources[name])))
            self.assertFalse(used, f'{name} uses {used}. Remove its file from Exclude in StoryViewer.csproj.')


if __name__ == '__main__':
    unittest.main()
