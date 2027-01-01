"""Stage and verify imported assets before replacing the active library."""
from contextlib import ExitStack
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time


def locate_resource(game):
    game = game.resolve()
    candidates = [game, game/'BlueArchive_Data/StreamingAssets/PUB/Resource',
                  game/'StreamingAssets/PUB/Resource', game/'PUB/Resource']
    for candidate in candidates:
        if (candidate/'Preload/TableBundles/ExcelDB.db').is_file():
            if not (candidate/'Catalog/MediaResources/MediaCatalog.bytes').is_file():
                raise ValueError('The installation is missing its media catalog.')
            if not (candidate/'GameData/Windows').is_dir():
                raise ValueError('Expected the Global PC installation with Windows asset bundles.')
            return candidate
    raise ValueError('Cannot find Preload/TableBundles/ExcelDB.db in the supplied Global PC installation.')


def run_live2d(run, project, python, node):
    run(python, project/'import/live2d.py')
    run(node, project/'import/live2d.mjs')
    run(python, project/'import/live2d_voices.py')
    run(python, project/'import/scene_fx.py')
    run(python, project/'import/weather.py')
    run(python, project/'import/emotes.py')


def run_stills(run, project, python, node, dotnet):
    run(python, project/'import/memories.py')
    run(node, project/'import/poses.mjs', '--memories')
    run(dotnet, project/'app/StoryViewer.dll', '--memories')


def rebuild_scripts(project, env, python, dotnet):
    """Recompile the story scripts in place, restoring them if anything fails."""
    assets = project/'Assets'
    backup = project/'.backups'/f'scripts-{time.time_ns()}'
    backup.mkdir(parents=True)
    shutil.copytree(assets/'scenes', backup/'scenes')
    shutil.copy2(assets/'library.json', backup/'library.json')
    env = dict(env, PYTHONPATH=str(project/'import'))

    def run(*command):
        subprocess.run([str(s) for s in command], cwd=project, env=env, check=True)

    try:
        run(python, '-c', 'import extract; extract.tables()')
        run(python, '-c', "from pathlib import Path; from story_labels import ui_labels; ui_labels(Path('.import/Localize.bin'))")
        run(dotnet, project/'app/StoryViewer.dll', '--compile')
        run(python, project/'tests/verify.py')
    except BaseException:
        shutil.copytree(backup/'scenes', assets/'scenes', dirs_exist_ok=True)
        shutil.copy2(backup/'library.json', assets/'library.json')
        print(f'Story scripts were restored from {backup}', flush=True)
        raise


def import_scripts(project, source, python, dotnet, table_key=None):
    """Compile the story scripts of an existing library again, without importing other assets."""
    env = dict(os.environ, BA_RESOURCE_ROOT=str(locate_resource(source)), PYTHONUNBUFFERED='1')
    if table_key:
        env['BA_TABLE_KEY'] = table_key
    rebuild_scripts(project, env, python, dotnet)


def import_live2d(project, source, python, node, dotnet, table_key=None):
    """Add the animated scenes to an existing library."""
    source = locate_resource(source)
    stage = Path(tempfile.mkdtemp(dir=project, prefix='.import-'))
    env = dict(os.environ, BA_RESOURCE_ROOT=str(source), PYTHONUNBUFFERED='1')
    if table_key:
        env['BA_TABLE_KEY'] = table_key

    def run(*command):
        subprocess.run([str(s) for s in command], cwd=stage, env=env, check=True)

    print(f'Importing animated scenes from {source}\nTemporary files in {stage}', flush=True)
    run_live2d(run, project, python, node)
    target = project/'Assets/live'
    if target.exists():
        previous = project/'.backups'/f'live-{time.time_ns()}'
        previous.parent.mkdir(exist_ok=True)
        target.rename(previous)
    (stage/'Assets/live').rename(target)
    shutil.rmtree(stage)
    rebuild_scripts(project, env, python, dotnet)


def import_stills(project, source, python, node, dotnet):
    """Draw the still pictures of the animated scenes again in an existing library."""
    source = locate_resource(source)
    stage = Path(tempfile.mkdtemp(dir=project, prefix='.import-'))
    env = dict(os.environ, BA_RESOURCE_ROOT=str(source), PYTHONUNBUFFERED='1')
    drawn = stage/'Assets/images'
    drawn.mkdir(parents=True)

    def run(*command):
        subprocess.run([str(s) for s in command], cwd=stage, env=env, check=True)

    print(f'Drawing stills from {source}\nTemporary files in {stage}', flush=True)
    run_stills(run, project, python, node, dotnet)
    stills = list(drawn.glob('*.webp'))
    for still in stills:
        still.replace(project/'Assets/images'/still.name)
    shutil.rmtree(stage)
    print(f'Stills drawn: {len(stills)}', flush=True)


def import_assets(project, source, python, node, dotnet, table_key=None):
    source = locate_resource(source)
    if shutil.disk_usage(project).free < 20*1024**3:
        print('Allow about 20 GiB for assets and temporary textures. Available space may be insufficient.', flush=True)
    stage = Path(tempfile.mkdtemp(dir=project, prefix='.import-'))
    env = dict(os.environ, BA_RESOURCE_ROOT=str(source), PYTHONUNBUFFERED='1')
    if table_key:
        env['BA_TABLE_KEY'] = table_key

    def run(*command):
        subprocess.run([str(s) for s in command], cwd=stage, env=env, check=True)

    print(f'Importing from {source}\nTemporary files in {stage}', flush=True)
    try:
        for script in ('extract.py', 'fonts.py', 'portraits.py'):
            run(python, project/'import'/script)
        run(node, project/'import/poses.mjs')
        for script in ('extras.py', 'videos.py', 'effects.py', 'battles.py'):
            run(python, project/'import'/script)
        run_stills(run, project, python, node, dotnet)
        run(dotnet, project/'app/StoryViewer.dll', '--compile')
        run_live2d(run, project, python, node)
        run(python, project/'import/interactions.py')
        run(python, project/'tests/verify.py')
    except BaseException:
        print(f'Import did not finish. The active library was preserved. Diagnostic files remain in {stage}', flush=True)
        raise
    publish_library(project, stage)
    shutil.rmtree(stage)


def publish_library(project, stage):
    """Keep the verified library and its source tables from the same import."""
    raw = stage/'.import'
    for name in ('ScenarioScript.bin', 'AcademyMessanger.bin', 'Localize.bin', 'ScenarioContentType.json'):
        if not (raw/name).is_file() or not (raw/name).stat().st_size:
            raise ValueError(f'Missing or empty import output: {raw/name}')

    # Leave temporary animation and rendering data in the staging folder.
    tables = stage/'tables'
    tables.mkdir()
    for path in [*raw.glob('*.bin'), raw/'ScenarioContentType.json']:
        path.rename(tables/path.name)

    stamp = time.time_ns()
    backups = project/'.backups'
    previous_assets = backups/f'Assets-{stamp}'
    with ExitStack() as rollback:
        for source, name in ((tables, '.import'), (stage/'Assets', 'Assets')):
            target = project/name
            if target.exists():
                backups.mkdir(exist_ok=True)
                previous = backups/f'{name.lstrip(".")}-{stamp}'
                target.rename(previous)
                rollback.callback(previous.rename, target)
            source.rename(target)
            rollback.callback(target.rename, source)
        rollback.pop_all()
    if previous_assets.exists():
        print(f'Previous library kept at {previous_assets}', flush=True)
