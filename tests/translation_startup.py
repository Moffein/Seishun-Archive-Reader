"""Run with python -B tests/translation_startup.py. Uses only temporary files."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
import fan_cache
from fan_cache import library_signature
from fan_translations.files import write_json
import translation_packs as packs


class Startup(unittest.TestCase):
    targets = {}

    def setUp(self):
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        # library_signature() rejects a workspace without a compiled library.
        self.library = Path('Assets/library.json')
        self.library.parent.mkdir()
        self.library.write_text('[]')
        self.first = packs.PACKS / 'a'
        self.second = packs.PACKS / 'b'
        for folder in (self.first, self.second):
            (folder / 'ScenarioScript').mkdir(parents=True)
        self.built = []

    def compile_stub(self, folder, folders=None, signature=None, cache=packs.CACHE):
        """Match compile_pack, replacing the matchers and the C# viewer."""
        self.built.append(folder.name)
        self.assertEqual(signature, library_signature())
        self.assertEqual(cache, packs.CACHE)
        if (folder / 'broken').exists():
            raise ValueError('bad input')
        reference = folder / 'Reference'
        reference.mkdir(exist_ok=True)
        (reference / 'groups.json').write_text('{}')
        source = folder / 'ScenarioScript/1.toml'
        write_json(cache / (folder.name + '.json'), dict(
            id=folder.name, scenes={}, text=source.read_text() if source.exists() else None))

        return {}, self.targets.get(folder.name) or [p.stem for p in source.parent.glob('*.toml')]

    def start(self, *args, code=0):
        self.built.clear()
        with (patch.object(packs, 'compile_pack', self.compile_stub),
              patch.object(packs.fan_diagnostics, 'display'),
              patch.object(sys, 'argv', ['import', *args]),
              contextlib.redirect_stdout(io.StringIO()),
              contextlib.redirect_stderr(io.StringIO()) as errors):
            self.assertEqual(packs.main(), code, errors.getvalue())
        return self.built.copy()

    def cached(self, name):
        return json.loads((packs.CACHE / (name + '.json')).read_text())

    def test_unchanged_and_forced(self):
        self.assertEqual(self.start('--changed'), ['a', 'b'])
        self.assertEqual(self.start('--changed'), [])
        self.assertEqual(self.start(), ['a', 'b'])
        self.assertEqual(self.start('--changed'), [])

    def test_only_changed_packs_rebuild(self):
        self.start('--changed')
        source = self.first / 'ScenarioScript/1.toml'
        source.write_text('one')
        self.assertEqual(self.start('--changed'), ['a'])
        source.rename(source.with_name('2.toml'))
        self.assertEqual(self.start('--changed'), ['a'])
        (packs.CACHE / 'b.json').unlink()
        self.assertEqual(self.start('--changed'), ['b'])
        self.assertEqual(self.start('--changed'), [])

    def test_failure_keeps_cache_and_retries(self):
        source = self.first / 'ScenarioScript/1.toml'
        source.write_text('old')
        self.start('--changed')
        source.write_text('updated')
        (self.second / 'ScenarioScript/1.toml').write_text('changed')
        broken = self.first / 'broken'
        broken.touch()
        # One bad pack must not stop the others.
        self.assertEqual(self.start('--changed', code=1), ['a', 'b'])
        self.assertEqual(self.cached('a')['text'], 'old')
        self.assertEqual(self.cached('b')['text'], 'changed')
        self.assertEqual(self.start('--changed', code=1), ['a'])
        broken.unlink()
        self.assertEqual(self.start('--changed'), ['a'])
        self.assertEqual(self.cached('a')['text'], 'updated')
        self.assertEqual(self.start('--changed'), [])

    def test_game_changes_rebuild_everything(self):
        self.start('--changed')
        Path('.import').mkdir()
        Path('.import/ScenarioScript.bin').touch()
        self.assertEqual(self.start('--changed'), ['a', 'b'])
        self.library.write_text('[{}]')
        self.assertEqual(self.start('--changed'), ['a', 'b'])
        # Dialogue is tracked per scene, so only its own pack is stale.
        (self.first / 'ScenarioScript/1.toml').touch()
        self.start('--changed')
        Path('Assets/scenes').mkdir()
        Path('Assets/scenes/1.json').write_text('[]')
        self.assertEqual(self.start('--changed'), ['a'])
        self.assertEqual(self.start('--changed'), [])

    def test_rewritten_files_do_not_rebuild(self):
        """An import replaces every file, often with the same content."""
        scenes = Path('Assets/scenes')
        scenes.mkdir()
        Path('.import').mkdir()
        Path('app').mkdir()
        Path('app/fan-compiler.txt').write_text('A.cs 1')
        files = [Path('.import/ScenarioScript.bin'), scenes / '1.json', scenes / '2.json', self.library,
                 self.first / 'ScenarioScript/1.toml']
        for path in files:
            path.write_text('[]')
        # The second pack has nameplates, so it depends on every scene.
        self.second.joinpath('ScenarioScript/2.toml').write_text('two')
        with patch.object(self, 'targets', {'b': ['*']}):
            self.assertEqual(self.start('--changed'), ['a', 'b'])
            for path in files:
                os.utime(path, (1, 1))
            self.assertEqual(self.start('--changed'), [])
            # The new dates are saved, so the files are read only once.
            with patch.object(fan_cache, 'digest', side_effect=AssertionError):
                self.assertEqual(self.start('--changed'), [])
            for path, built in ((files[0], ['a', 'b']), (files[1], ['a', 'b']), (files[2], ['b']), (files[4], ['a'])):
                path.write_text('{}')  # Same size.
                os.utime(path, (2, 2))
                self.assertEqual(self.start('--changed'), built, path)
                self.assertEqual(self.start('--changed'), [])

    def test_viewer_updates(self):
        app = Path('app')
        app.mkdir()
        viewer, version = app / 'StoryViewer.dll', app / 'fan-compiler.txt'
        viewer.write_text('one')
        self.start('--changed')
        # A viewer built before the list existed counts as one file.
        os.utime(viewer, (1, 1))
        self.assertEqual(self.start('--changed'), [])
        viewer.write_text('two')
        self.assertEqual(self.start('--changed'), ['a', 'b'])
        version.write_text('A.cs 1\nB.cs 2\n')
        self.assertEqual(self.start('--changed'), ['a', 'b'])
        viewer.write_text('three')
        version.write_text('B.cs 2\nA.cs 1\n')
        self.assertEqual(self.start('--changed'), [])
        version.write_text('A.cs 1\nB.cs 3\n')
        self.assertEqual(self.start('--changed'), ['a', 'b'])

    def test_old_record_rebuilds_once(self):
        self.start('--changed')
        records = json.loads(fan_cache.STATE.read_text())
        write_json(fan_cache.STATE, {name: [r[0], r[2], r[3]] for name, r in records.items()})
        self.assertEqual(self.start('--changed'), ['a', 'b'])
        self.assertEqual(self.start('--changed'), [])

    def test_missing_library_is_an_error(self):
        self.library.unlink()
        with self.assertRaises(FileNotFoundError):
            self.start('--changed')
        self.assertEqual(self.built, [])

    def test_recovery_precedes_pruning(self):
        self.start()
        marker = packs.ROOT / '.pending/a.json'
        marker.write_text('{}')
        with patch.object(packs, 'prune', side_effect=AssertionError):
            self.assertEqual(self.start('--changed', code=1), [])
        self.assertTrue(marker.exists())

    def test_second_launch(self):
        self.start()
        (self.first / 'ScenarioScript/1.toml').write_text('changed')
        script = Path(packs.__file__).resolve()
        with packs.startup_lock(packs.ROOT):
            for args, code, text in ((['--changed'], 0, 'ones that are ready'), ([], 1, 'Try again')):
                # A real second process, since the lock belongs to the operating system.
                result = subprocess.run([sys.executable, '-B', script, *args], capture_output=True, text=True)
                self.assertEqual((result.returncode, result.stderr), (code, ''))
                self.assertIn(text, result.stdout)
        self.assertEqual(self.start('--changed'), ['a'])

    def test_removal(self):
        self.start('--changed')
        report = packs.CACHE / 'Reports/a.json'
        report.parent.mkdir()
        report.touch()
        self.first.rename('disabled')
        self.assertEqual(self.start('--changed'), [])
        self.assertFalse((packs.CACHE / 'a.json').exists())
        self.assertFalse(report.exists())
        self.assertTrue((packs.CACHE / 'b.json').exists())


if __name__ == '__main__':
    unittest.main()
