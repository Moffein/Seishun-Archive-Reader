"""Run with python -B tests/community_updates_test.py."""
import contextlib
import errno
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
from community_updates import Updates


class CommunityUpdates(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.pack = self.root / 'Packs/sample'
        (self.pack / 'Fonts').mkdir(parents=True)
        (self.pack / 'Fonts/Bold.ttf').write_bytes(b'font')
        (self.pack / 'manifest.json').write_text(json.dumps(dict(id='sample', source='MSBA', name='Custom')))
        (self.pack / 'text').write_text('old')
        self.source = self.root / 'Mapped'
        self.source.mkdir()
        self.file = self.source / 'ScenarioScript.json'
        self.file.write_text('one')
        self.manager = Updates(self.root, self.compile)
        self.check()

    def compile(self, pack, cache):
        (cache / 'Reports').mkdir()
        (cache / 'Reports/sample.json').write_text('{"compiledText": 1}')
        (cache / 'sample.json').write_text((pack / 'text').read_text())

    def install(self, stage, meta):
        pack = stage / 'Packs/sample'
        (pack / 'Reference').mkdir(parents=True)
        (pack / 'text').write_text(self.file.read_text())

    def check(self):
        self.manager.check('sample', 'MSBA', [('mapped', self.source, '*.json')], self.install)

    def interrupt(self, stop):
        # Kill the publisher after the filesystem operation, before Python can unwind.
        stage = self.root / 'stage'
        paths = ['Packs/sample/text', 'Imports/sample.zip', 'Cache/Reports/sample.json', 'Cache/sample.json']
        for name in paths:
            for base, value in ((self.root, 'old'), (stage, 'new')):
                path = base / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(value)
        child = """
import os, sys
from pathlib import Path
from community_updates import publish
root = Path(sys.argv[1])
rename = Path.rename
moves = 0
def interrupted(path, target):
    global moves
    rename(path, target)
    moves += 1
    if moves == int(sys.argv[2]):
        os._exit(42)
Path.rename = interrupted
publish(root, root / 'stage', 'sample')
"""
        result = subprocess.run([sys.executable, '-B', '-c', child, self.root, str(stop)], cwd=sys.path[0])
        self.assertEqual(result.returncode, 42)
        return paths

    def test_interrupted_publication(self):
        import community_updates
        for stop in range(1, 9):
            with self.subTest(move=stop):
                paths = self.interrupt(stop)
                community_updates.recover(self.root)
                community_updates.recover(self.root)
                for name in paths:
                    self.assertEqual((self.root / name).read_text(), 'old')

    def test_locked_recovery_resumes(self):
        import community_updates
        paths = self.interrupt(8)
        rename = Path.rename

        def locked(path, destination):
            if destination == self.root / 'Cache/Reports/sample.json':
                raise PermissionError('busy')
            return rename(path, destination)

        with patch.object(Path, 'rename', locked), self.assertRaises(community_updates.RecoveryError):
            community_updates.recover(self.root)
        self.assertTrue((self.root / '.pending/sample.json').exists())
        community_updates.recover(self.root)
        for name in paths:
            self.assertEqual((self.root / name).read_text(), 'old')
        self.assertFalse((self.root / '.pending/sample.json').exists())

    def test_concurrent_startup(self):
        from community_updates import RefreshRunning, startup_lock
        with startup_lock(self.root):
            with self.assertRaises(RefreshRunning), startup_lock(self.root):
                self.fail('Second publisher acquired the lock')
        with startup_lock(self.root):
            pass

    def test_drive_without_locks(self):
        from community_updates import startup_lock
        lock = 'msvcrt.locking' if os.name == 'nt' else 'fcntl.flock'
        entered = False
        with (patch(lock, side_effect=OSError(errno.ENOLCK, 'No locks available')),
              contextlib.redirect_stderr(io.StringIO()) as errors, startup_lock(self.root)):
            entered = True
        self.assertTrue(entered)
        self.assertIn('Open only one viewer', errors.getvalue())

    def test_update(self):
        with patch('community_updates.digest', side_effect=AssertionError):
            self.check()
        self.file.write_text('new translation')
        self.check()
        self.assertEqual((self.root / 'Cache/sample.json').read_text(), 'new translation')
        self.assertEqual((self.pack / 'Fonts/Bold.ttf').read_bytes(), b'font')
        self.assertEqual(json.loads((self.pack / 'manifest.json').read_text())['name'], 'Custom')
        self.assertEqual(next(self.root.glob('Backups/*/Packs/sample/text')).read_text(), 'old')
        self.manager.published.clear()
        self.check()
        self.assertFalse(self.manager.published)

    def test_failure_and_retry(self):
        self.file.write_text('new version')
        with patch.object(self.manager, 'compile_candidate', side_effect=subprocess.CalledProcessError(1, 'test')):
            with self.assertRaises(ValueError):
                self.check()
        self.assertEqual((self.pack / 'text').read_text(), 'old')
        self.check()
        self.assertEqual((self.pack / 'text').read_text(), 'new version')

    def test_rollback(self):
        self.file.write_text('new version')
        rename = Path.rename
        def locked(path, destination):
            if destination == self.root / 'Cache/sample.json':
                raise PermissionError('busy')
            return rename(path, destination)
        with patch.object(Path, 'rename', locked):
            with self.assertRaises(PermissionError):
                self.check()
        self.assertEqual((self.pack / 'text').read_text(), 'old')

    def test_changed_during_compile(self):
        def changed(pack, cache):
            self.compile(pack, cache)
            self.file.write_text('newer')
        self.file.write_text('new')
        self.manager.compile_candidate = changed
        with self.assertRaises(ValueError):
            self.check()
        self.assertEqual((self.pack / 'text').read_text(), 'old')


if __name__ == '__main__':
    unittest.main()
