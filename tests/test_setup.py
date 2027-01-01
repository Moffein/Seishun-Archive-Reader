import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'setup'))
import backups
import importer
import recovery
import video_languages
spec = importlib.util.spec_from_file_location('viewer_setup', root/'setup/install.py')
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class SetupTests(unittest.TestCase):
    def test_fonts_only_requires_an_existing_library(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(setup, 'ROOT', Path(tmp)):
            with self.assertRaisesRegex(ValueError, 'existing imported story library'):
                setup.main(['--fonts-only'])

    def resource(self, folder):
        resource = folder/'BlueArchive_Data/StreamingAssets/PUB/Resource'
        for file in ('Preload/TableBundles/ExcelDB.db','Catalog/MediaResources/MediaCatalog.bytes'):
            path = resource/file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'fixture')
        (resource/'GameData/Windows').mkdir(parents=True)
        return resource

    def test_external_install_paths(self):
        with tempfile.TemporaryDirectory(prefix='story with spaces ') as tmp:
            # Setup returns the full path. On GitHub's Windows runner the temporary folder is a short one, RUNNER~1.
            folder = Path(tmp).resolve()
            resource = self.resource(folder)
            for candidate in (folder, folder/'BlueArchive_Data', resource, resource.parent.parent):
                self.assertEqual(importer.locate_resource(candidate), resource)

    def test_failed_import_preserves_active_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            resource = self.resource(folder/'source')
            (folder/'Assets').mkdir()
            (folder/'Assets/library.json').write_text('["existing"]')
            with patch.object(importer.shutil, 'disk_usage') as disk, patch.object(importer.subprocess, 'run') as command:
                disk.return_value.free = 32*1024**3
                command.side_effect = subprocess.CalledProcessError(1, ['fixture'])
                with self.assertRaises(subprocess.CalledProcessError):
                    importer.import_assets(folder, resource, sys.executable, 'node', 'dotnet')
            self.assertEqual((folder/'Assets/library.json').read_text(), '["existing"]')
            self.assertTrue(list(folder.glob('.import-*')))

    def test_stills_replace_only_their_own_pictures(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            resource = self.resource(folder/'source')
            images = folder/'Assets/images'
            images.mkdir(parents=True)
            for name in ('one_home.webp', 'two_home.webp', 'street.jpg'):
                (images/name).write_text('old')

            def draw(command, cwd, **_):
                if '--memories' in command and 'StoryViewer' in command[1]:
                    (cwd/'Assets/images/one_home.webp').write_text('new')

            with patch.object(importer.subprocess, 'run', draw):
                importer.import_stills(folder, resource, sys.executable, 'node', 'dotnet')
            self.assertEqual({path.name: path.read_text() for path in images.iterdir()},
                             {'one_home.webp': 'new', 'two_home.webp': 'old', 'street.jpg': 'old'})
            self.assertFalse(list(folder.glob('.import-*')))

    def test_archive_cannot_escape_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            archive = folder/'test.zip'
            with zipfile.ZipFile(archive,'w') as stream:
                stream.writestr('../escaped.txt','fixture')
            with self.assertRaises(ValueError):
                setup.unpack(archive, folder/'out')
            self.assertFalse((folder/'escaped.txt').exists())

    def staged_tables(self, stage):
        raw = stage/'.import'
        raw.mkdir()
        for name in ('ScenarioScript.bin', 'AcademyMessanger.bin', 'Localize.bin',
                     'Character.bin', 'ScenarioContentType.json', 'cab-index.json'):
            (raw/name).write_text('new')
        (raw/'live').mkdir()

    def test_fresh_library_keeps_only_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            stage = project/'stage'
            (stage/'Assets').mkdir(parents=True)
            self.staged_tables(stage)
            importer.publish_library(project, stage)
            self.assertEqual({f.name for f in (project/'.import').iterdir()},
                             {'ScenarioScript.bin', 'AcademyMessanger.bin', 'Localize.bin',
                              'Character.bin', 'ScenarioContentType.json'})

    def test_table_and_asset_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            stage = project/'.import-stage'
            stage.mkdir()
            self.staged_tables(stage)
            (project/'.import').mkdir()
            (project/'.import/ScenarioScript.bin').write_text('old')
            (project/'Assets').mkdir()
            (project/'Assets/library.json').write_text('old')
            (stage/'Assets').mkdir()
            # Another program holds the library open, after the tables were moved.
            move = recovery.move

            def locked(source, target):
                if source == project/'Assets':
                    raise PermissionError('in use')
                move(source, target)

            with patch.object(recovery, 'move', locked), self.assertRaises(PermissionError):
                importer.publish_library(project, stage)
            self.assertEqual((project/'.import/ScenarioScript.bin').read_text(), 'old')
            self.assertEqual((project/'Assets/library.json').read_text(), 'old')
            # The finished import is not lost. The next run of setup puts it in place.
            recovery.recover(project)
            self.assertEqual((project/'.import/ScenarioScript.bin').read_text(), 'new')
            self.assertFalse((project/'Assets/library.json').exists())

    def test_missing_tables_stop_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            stage = project/'stage'
            (stage/'Assets').mkdir(parents=True)
            self.staged_tables(stage)
            (stage/'.import/ScenarioScript.bin').write_bytes(b'')
            with self.assertRaisesRegex(ValueError, 'ScenarioScript'):
                importer.publish_library(project, stage)
            self.assertFalse((project/'Assets').exists())

    def test_successful_import_keeps_previous_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            resource = self.resource(folder/'source')
            (folder/'Assets').mkdir()
            (folder/'Assets/library.json').write_text('["old"]')
            (folder/'.import').mkdir()
            (folder/'.import/ScenarioScript.bin').write_text('old')
            def step(command, cwd, **_):
                if not (Path(cwd)/'.import').exists():
                    self.staged_tables(Path(cwd))
                stage = Path(cwd)/'Assets'
                stage.mkdir(exist_ok=True)
                (stage/'library.json').write_text('["new"]')
            with patch.object(importer.shutil, 'disk_usage') as disk, patch.object(importer.subprocess, 'run', side_effect=step):
                disk.return_value.free = 32*1024**3
                importer.import_assets(folder, resource, sys.executable, 'node', 'dotnet')
            self.assertEqual((folder/'Assets/library.json').read_text(), '["new"]')
            self.assertEqual(next((folder/'.backups').glob('Assets-*/library.json')).read_text(), '["old"]')
            self.assertEqual((folder/'.import/ScenarioScript.bin').read_text(), 'new')
            self.assertEqual(next((folder/'.backups').glob('import-*/ScenarioScript.bin')).read_text(), 'old')
            self.assertFalse(list(folder.glob('.import-*')))


class InterruptionTests(unittest.TestCase):
    """Setup can be killed at any point, without a chance to clean up."""
    def setUp(self):
        self.project = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='setup with spaces ')))
        (self.project/'.tools').mkdir()

    def write(self, **files):
        for name, text in files.items():
            path = self.project/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    def killed(self, code, moves):
        """Run code in another process that ends without cleanup before the given move."""
        script = f"""
import os, sys
from pathlib import Path
sys.path.insert(0, {str(root/'setup')!r})
import recovery
project, move, left = Path({str(self.project)!r}), recovery.move, {moves}
def stop_before(source, target):
    global left
    if not left:
        os._exit(99)
    left -= 1
    move(source, target)
recovery.move = stop_before
{code}"""
        return subprocess.run([sys.executable, '-B', '-c', script], stdout=subprocess.DEVNULL).returncode == 99

    def test_publication_finishes_on_the_next_run(self):
        for moves in range(4):
            with self.subTest(moves=moves):
                self.write(**{'.import/a.bin': 'old', 'Assets/library.json': 'old',
                              '.import-x/tables/a.bin': 'new', '.import-x/Assets/library.json': 'new'})
                backups = [f'.backups/import-{moves}', f'.backups/Assets-{moves}']
                self.assertTrue(self.killed(f"""recovery.publish(project, project/'.import-x',
                    [('tables', '.import', {backups[0]!r}), ('Assets', 'Assets', {backups[1]!r})])""", moves))
                recovery.recover(self.project)
                recovery.remove_leftovers(self.project)
                for name in ('.import/a.bin', 'Assets/library.json'):
                    self.assertEqual((self.project/name).read_text(), 'new')
                self.assertEqual((self.project/backups[0]/'a.bin').read_text(), 'old')
                self.assertEqual((self.project/backups[1]/'library.json').read_text(), 'old')
                self.assertFalse((self.project/'.import-x').exists())

    def test_scripts_are_restored_on_the_next_run(self):
        names = ('.import/a.bin', 'Assets/library.json', 'Assets/scenes/1.json')
        rebuild = f"""
with recovery.script_backup(project):
    for name in {names!r}:
        (project/name).write_text('new')
    if stop: os._exit(99)
"""
        for stop, moves, expected in ((False, 0, 'old'), (True, 9, 'old'), (False, 1, 'old'), (False, 9, 'new')):
            with self.subTest(stop=stop, moves=moves):
                self.write(**dict.fromkeys(names, 'old'))
                self.assertEqual(self.killed(f'stop = {stop}'+rebuild, moves), expected == 'old')
                recovery.recover(self.project)
                recovery.remove_leftovers(self.project)
                self.assertEqual({(self.project/name).read_text() for name in names}, {expected})
                self.assertFalse((self.project/'.backups').exists())

    def test_application_returns_if_it_was_moved_aside(self):
        self.write(**{'.backups/app-1/StoryViewer.dll': 'old'})
        recovery.recover(self.project)
        self.assertEqual((self.project/'app/StoryViewer.dll').read_text(), 'old')

    def test_damaged_record_does_not_block_setup(self):
        self.write(**{'.import-x/publish.json': '[["tables"', 'Assets/library.json': 'old'})
        recovery.recover(self.project)
        recovery.remove_leftovers(self.project)
        self.assertEqual({path.name for path in self.project.iterdir()}, {'Assets', '.tools'})

    def test_cleanup_keeps_what_the_reader_and_rebuilds_need(self):
        keep = ['.tools/node-win-x64/node.exe', '.tools/node-linux-x64/bin/node', '.tools/dotnet-win-x64/dotnet.exe',
                '.tools/vgmstream-win-x64/vgmstream-cli.exe', '.tools/python/cpython/python.exe', '.tools/nuget/a',
                '.tools/uv/uv.exe', '.venv/pyvenv.cfg', '.table-format', '.import/a.bin', 'Assets/video/a.mp4',
                'UserAssets/progress.json', 'import/node_modules/a', 'viewer/Program.cs', 'app/StoryViewer.dll',
                '.backups/Assets-1/library.json', '.backups/import-1/a.bin', '.backups/live-1/a', '.backups/scripts-1/a']
        remove = ['.tools/downloads/a.zip', '.tools/cache/uv/a', '.tools/uv-install.ps1', '.tools/node-a1b2c3_4/a',
                  '.tools/.stage-abc/a', '.tools/previous-venv-1/a', '.import-abc/Assets/a', '.publish-abc/a',
                  '.table-format.abc', '.import/a.bin.part', 'Assets/video/a.mp4.part', '.setup-state.json',
                  'viewer/obj/a', 'viewer/bin/a', '.backups/app-1/a', '.backups/.partial-restore-scripts-1/a']
        self.write(**dict.fromkeys(keep+remove, 'x'))
        recovery.recover(self.project)
        recovery.remove_leftovers(self.project)
        recovery.remove_downloads(self.project)
        self.assertEqual({path.relative_to(self.project).as_posix() for path in self.project.rglob('*') if path.is_file()},
                         set(keep))

    def test_only_one_setup_at_a_time(self):
        with recovery.setup_lock(self.project):
            with self.assertRaisesRegex(RuntimeError, 'already running'):
                with recovery.setup_lock(self.project):
                    pass
        with recovery.setup_lock(self.project):
            pass

    def test_stopped_import_leaves_nothing_behind(self):
        with self.assertRaises(KeyboardInterrupt), recovery.import_stage(self.project):
            raise KeyboardInterrupt
        self.assertFalse(list(self.project.glob('.import-*')))


class VideoLanguageTests(unittest.TestCase):
    def answer(self, *answers, given=None, terminal=True):
        with patch('sys.stdin.isatty', return_value=terminal), patch('builtins.input', side_effect=answers) as ask:
            chosen = video_languages.choose(given)
        self.assertEqual(ask.call_count, len(answers))
        return chosen

    def test_answers(self):
        everything = ['en', 'ja', 'ko', 'th', 'zh-TW']
        for answer, expected in (('', ['en', 'ja', 'ko']), ('  ', ['en', 'ja', 'ko']), ('All', everything),
                                 ('kr', ['ko']), ('TW, en', ['en', 'zh-TW']), ('Korean+thai', ['ko', 'th']),
                                 ('zh-tw jp JP', ['ja', 'zh-TW'])):
            with self.subTest(answer=answer):
                self.assertEqual(self.answer(answer), expected)
                self.assertEqual(self.answer(given=answer), expected)

    def test_unknown_language_is_asked_again(self):
        self.assertEqual(self.answer('EN FR', 'EN'), ['en'])
        with self.assertRaises(SystemExit), patch('sys.stderr', io.StringIO()):
            setup.arguments(['--video-languages', 'FR'])

    def test_unattended_setup_uses_the_default(self):
        self.assertEqual(self.answer(terminal=False), ['en', 'ja', 'ko'])

    def test_only_video_imports_ask(self):
        """Stops at the next step after the question, before anything is installed."""
        class Stop(Exception):
            pass

        with tempfile.TemporaryDirectory() as tmp, patch.multiple(setup, ROOT=Path(tmp), TOOLS=Path(tmp)/'.tools'), \
                patch.object(importer, 'locate_resource', return_value=Path(tmp)), \
                patch.object(setup, 'install_python_packages', side_effect=Stop), \
                patch.dict(os.environ, BA_SETUP_UV='uv'):
            for name in ('library.json', 'live/index.json'):
                (Path(tmp)/'Assets'/name).parent.mkdir(parents=True, exist_ok=True)
                (Path(tmp)/'Assets'/name).write_text('[]')
            for option, asks in (([], True), (['--videos-only'], True), (['--fonts-only'], False),
                                 (['--battles-only'], False), (['--menu-music-only'], False), (['--skip-import'], False)):
                with self.subTest(option=option), patch.object(video_languages, 'choose') as choose:
                    with self.assertRaises(Stop):
                        setup.install(setup.arguments([*option, 'game']))
                    self.assertEqual(choose.called, asks)


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.project = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.project/'.backups'
        for name in ('Assets-3000000000', 'import-3000000000', 'Assets-2000000000', 'import-2000000000-2',
                     'live-1000000000', 'notes', '.partial-Assets-1', 'app-1'):
            (self.folder/name).mkdir(parents=True)
            (self.folder/name/'library.json').write_text('x')

    def answer(self, *answers, terminal=True):
        """Return the backups that are gone after these answers."""
        before = {path.name for path in self.folder.iterdir()}
        with patch('sys.stdin.isatty', return_value=terminal), patch('builtins.input', side_effect=answers) as ask:
            self.assertTrue(backups.offer_backups(self.project))
        self.assertEqual(ask.call_count, len(answers))
        return before - {path.name for path in self.folder.iterdir()}

    def test_newest_first_and_pairs_together(self):
        self.assertEqual([[path.name for path in paths] for _, paths in backups.find_backups(self.project)],
                         [['Assets-3000000000', 'import-3000000000'], ['Assets-2000000000', 'import-2000000000-2'],
                          ['live-1000000000']])

    def test_nothing_is_deleted_without_a_clear_answer(self):
        for answers in (('',), ('none',), ('all', 'n', ''), ('2', '', ''), ('4', '0', '-1', '1 x', '1-2', ''),
                        (EOFError,), (KeyboardInterrupt,), ('all', KeyboardInterrupt)):
            with self.subTest(answers=answers):
                self.assertEqual(self.answer(*answers), set())
        self.assertEqual(self.answer(terminal=False), set())

    def test_chosen_backups_are_deleted(self):
        self.assertEqual(self.answer('2, 3', 'y'), {'Assets-2000000000', 'import-2000000000-2', 'live-1000000000'})

    def test_all_deletes_backups_only(self):
        self.answer('ALL', 'yes')
        self.assertEqual({path.name for path in self.folder.iterdir()}, {'notes', '.partial-Assets-1', 'app-1'})
        self.assertFalse(backups.offer_backups(self.project))

    def test_locked_backup_stays_listed(self):
        with patch.object(backups, 'move', side_effect=PermissionError('in use')):
            self.assertEqual(self.answer('1', 'y'), set())


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.tools = self.folder/'.tools'
        self.tools.mkdir()
        self.enterContext(patch.multiple(setup, ROOT=self.folder, TOOLS=self.tools))

    def test_short_download_is_tried_again(self):
        digest = setup.hashlib.sha256(b'complete').hexdigest()
        answers = [io.BytesIO(b'comp'), io.BytesIO(b'complete')]
        with patch.object(setup.urllib.request, 'urlopen', side_effect=answers), patch.object(setup.time, 'sleep'):
            archive = setup.checked_archive('https://example.invalid/tool.zip', digest, 'sha256')
        self.assertEqual(archive.read_bytes(), b'complete')
        self.assertEqual([path.name for path in archive.parent.iterdir()], ['tool.zip'])

    def test_tool_folder_is_complete_or_absent(self):
        archive = self.folder/'tool.zip'
        with zipfile.ZipFile(archive, 'w') as stream:
            stream.writestr('tool-1/new.txt', 'new')
        target = self.tools/'tool'
        target.mkdir()
        (target/'old.txt').write_text('half of an earlier version')
        with patch.object(setup, 'unpack', side_effect=OSError('disk full')), self.assertRaises(OSError):
            setup.install_tool(archive, target)
        self.assertFalse((target/recovery.MARKER).exists())
        setup.install_tool(archive, target, single_folder=True)
        self.assertEqual({path.name for path in target.iterdir()}, {'new.txt', recovery.MARKER})
        self.assertEqual([path.name for path in self.tools.iterdir()], ['tool'])

    def test_unfinished_tools_are_not_trusted(self):
        suffix = setup.RID
        for name in ('dotnet', 'node'):
            (self.tools/f'{name}-{suffix}').mkdir()
        system = self.folder/'system'
        with patch.object(setup.shutil, 'which', return_value=str(system)), \
                patch.object(setup, 'dotnet_ready', return_value=True), \
                patch.object(setup, 'output', return_value='v24.0.0'), \
                patch.object(setup, 'npm_cli', return_value=self.folder/'npm-cli.js'):
            self.assertEqual(setup.dotnet_tool(), system)
            self.assertEqual(setup.node_tool()[0], system)
        # The reader would prefer these folders.
        self.assertFalse(list(self.tools.iterdir()))

    def test_unfinished_python_environment_is_rebuilt(self):
        (self.folder/'import').mkdir()
        for name in ('requirements.txt', 'excludes.txt'):
            (self.folder/'import'/name).write_text(name)
        stale = self.folder/'.venv/half-installed'
        stale.parent.mkdir()
        stale.write_text('x')

        def run(command, **_):
            (self.folder/'.venv').mkdir(exist_ok=True)

        with patch.object(setup, 'run', side_effect=run) as commands, \
                patch.object(setup, 'configure_unity_exports'), patch.object(setup, 'output', return_value='1'):
            setup.install_python_packages('uv')
            self.assertFalse(stale.exists())
            self.assertEqual(commands.call_count, 2)
            setup.install_python_packages('uv')
            self.assertEqual(commands.call_count, 2)
            (self.folder/'import/requirements.txt').write_text('changed')
            setup.install_python_packages('uv')
            self.assertEqual(commands.call_count, 4)


class TableKeyTests(unittest.TestCase):
    def setUp(self):
        import secrets
        try:
            import sqlcipher3
        except ImportError:
            self.skipTest('Requires the import dependencies')
        spec = importlib.util.spec_from_file_location('tables', root/'import/extract.py')
        self.tables = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.tables)
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.tables.root = folder
        self.saved = self.tables.KEY_FILE = folder/'.table-format'
        self.path = folder/'Preload/TableBundles/ExcelDB.db'
        self.path.parent.mkdir(parents=True)
        self.enterContext(patch.dict(os.environ, BA_TABLE_KEY=''))
        self.key = secrets.token_hex(32)
        self.other = secrets.token_hex(32)

    def create(self, key=None):
        db = self.tables.sqlcipher3.connect(str(self.path))
        try:
            if key:
                db.execute(f"""PRAGMA key="x'{key}'" """)
            db.execute('CREATE TABLE fixture (id INTEGER)')
        finally:
            db.close()

    def test_prompt_reuse_and_forced_replacement(self):
        self.create(self.key)
        with patch.object(self.tables, 'prompt_key', side_effect=['invalid', self.key]) as ask:
            self.tables.database().close()
            self.tables.database().close()
            self.assertEqual(ask.call_count, 2)
        self.assertTrue(self.saved.read_text().strip() == self.key)
        with patch.object(self.tables, 'prompt_key', return_value=self.key) as ask:
            self.tables.database(force_prompt=True).close()
            ask.assert_called_once()

    def test_stale_key_and_cancellation(self):
        self.create(self.key)
        self.saved.write_text(self.other)
        with patch('sys.stdin.isatty', return_value=True), patch('getpass.getpass', return_value=''):
            with self.assertRaisesRegex(ValueError, 'cancelled'):
                self.tables.database()
        self.assertTrue(self.saved.read_text() == self.other)
        with patch.object(self.tables, 'prompt_key', return_value=self.key):
            self.tables.database().close()
        self.assertTrue(self.saved.read_text().strip() == self.key)

    def test_unattended(self):
        self.create(self.key)
        with patch('sys.stdin.isatty', return_value=False):
            with self.assertRaisesRegex(ValueError, 'terminal'):
                self.tables.database()
            os.environ['BA_TABLE_KEY'] = self.key
            self.tables.database().close()
            self.assertFalse(self.saved.exists())

    def test_plaintext(self):
        self.create()
        with patch.object(self.tables, 'prompt_key') as ask:
            db = self.tables.database(force_prompt=True)
            try:
                self.assertEqual(db.execute('PRAGMA query_only').fetchone(), (1,))
            finally:
                db.close()
            ask.assert_not_called()
        self.assertFalse(self.saved.exists())


if __name__ == '__main__':
    unittest.main()
