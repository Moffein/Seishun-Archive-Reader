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
import importer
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
            folder = Path(tmp)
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
            stage = project/'stage'
            stage.mkdir()
            self.staged_tables(stage)
            (project/'.import').mkdir()
            (project/'.import/ScenarioScript.bin').write_text('old')
            (project/'Assets').mkdir()
            (project/'Assets/library.json').write_text('old')
            # Simulate failure of the final rename after installing the tables.
            with self.assertRaises(OSError):
                importer.publish_library(project, stage)
            self.assertEqual((project/'.import/ScenarioScript.bin').read_text(), 'old')
            self.assertEqual((project/'Assets/library.json').read_text(), 'old')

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
