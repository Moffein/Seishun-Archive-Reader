"""Keep setup safe to stop at any point: one run at a time, whole folders only, leftovers removed.

Every step works in a temporary folder and moves the result into place once it is complete.
A folder that setup fills in place holds MARKER only after its last step.
"""
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time

MARKER = '.setup-complete'
# In an import folder: verified, and waiting to be moved into place.
PENDING = 'publish.json'
SCRIPTS = 'restore-scripts-'
MOVE_ATTEMPTS = 20


@contextmanager
def setup_lock(root):
    """Two runs must not clean up after each other. The system releases the lock if setup is killed."""
    (root/'.tools').mkdir(exist_ok=True)
    with (root/'.tools/setup.lock').open('a+b') as stream:
        try:
            if os.name == 'nt':
                import msvcrt
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, PermissionError):
            raise RuntimeError('Setup is already running in another window.') from None
        except OSError as error:
            # Some network drives have no locks.
            print(f'Cannot lock this folder ({error}). Run only one setup at a time.', flush=True)
        yield


def write_text(path, text):
    """Replace a file in one step, so that it never holds half of its content."""
    temp = path.with_name(path.name+'.tmp')
    with temp.open('w', encoding='utf-8') as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())
    temp.replace(path)


def is_complete(folder, stamp):
    try:
        return (folder/MARKER).read_text(encoding='utf-8') == stamp
    except (OSError, UnicodeDecodeError):
        return False


def move(source, target):
    """Rename a folder. On Windows a virus scanner can hold new files for a few seconds."""
    for attempt in range(MOVE_ATTEMPTS):
        try:
            source.rename(target)
            return
        except PermissionError:
            if attempt == MOVE_ATTEMPTS-1:
                raise
            time.sleep(0.5)


def discard(path):
    """Delete something that nothing uses. Whatever is still open is left for the next run."""
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path, ignore_errors=True)
    else:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
    return not path.exists()


def remove_folder(root, folder):
    """Take a folder out of use in one step, then delete it."""
    if folder.exists():
        aside = Path(tempfile.mkdtemp(dir=root/'.tools', prefix='.stage-'))
        move(folder, aside/'old')
        discard(aside)


def publish(project, stage, moves):
    """Move verified folders into place together. Each move is (path in stage, path in project, backup)."""
    for source, _, _ in moves:
        if not (stage/source).is_dir():
            raise FileNotFoundError(f'Missing import output: {stage/source}')
    write_text(stage/PENDING, json.dumps(moves))
    finish_publish(project, stage)


def finish_publish(project, stage):
    """Also completes a publication that was cut short: a source that is gone was already moved."""
    with ExitStack() as rollback:
        for source, target, backup in json.loads((stage/PENDING).read_text(encoding='utf-8')):
            source, target, backup = stage/source, project/target, project/backup
            if not source.exists() and target.exists():
                continue
            if target.exists():
                while backup.exists():
                    backup = backup.with_name(backup.name+'-2')
                backup.parent.mkdir(exist_ok=True)
                move(target, backup)
                rollback.callback(move, backup, target)
            move(source, target)
            rollback.callback(move, target, source)
        rollback.pop_all()
    (stage/PENDING).unlink()


@contextmanager
def import_stage(project):
    """A temporary folder for one import. Kept after an error, until the next run of setup."""
    stage = Path(tempfile.mkdtemp(dir=project, prefix='.import-'))
    try:
        yield stage
    except BaseException as error:
        if (stage/PENDING).is_file():
            print('The import is complete but could not be moved into place. Close the reader and every window '
                  'that shows its files,\nthen run setup with --skip-import to finish it.', flush=True)
        elif isinstance(error, KeyboardInterrupt):
            print('Import stopped. The active library was preserved. Removing temporary files.', flush=True)
            discard(stage)
        else:
            print('Import did not finish. The active library was preserved. Diagnostic files remain in '
                  f'{stage}\nuntil you run setup again.', flush=True)
        raise
    discard(stage)


@contextmanager
def script_backup(project):
    """Put the story scripts and their source tables back if rebuilding them in place fails or is cut short."""
    backups = project/'.backups'
    backups.mkdir(exist_ok=True)
    backup = backups/f'{SCRIPTS}{time.time_ns()}'
    partial = backups/('.partial-'+backup.name)
    partial.mkdir()
    shutil.copytree(project/'Assets/scenes', partial/'scenes')
    shutil.copy2(project/'Assets/library.json', partial/'library.json')
    if (project/'.import').is_dir():
        shutil.copytree(project/'.import', partial/'tables')
    move(partial, backup)
    try:
        yield
    except BaseException:
        restore_scripts(project, backup)
        raise
    discard_backup(backup)


def restore_scripts(project, backup):
    shutil.copytree(backup/'scenes', project/'Assets/scenes', dirs_exist_ok=True)
    shutil.copy2(backup/'library.json', project/'Assets/library.json')
    if (backup/'tables').is_dir():
        shutil.copytree(backup/'tables', project/'.import', dirs_exist_ok=True)
    print('The previous story scripts were restored.', flush=True)
    discard_backup(backup)


def discard_backup(backup):
    # Renamed first: a half-deleted backup must never be restored.
    partial = backup.with_name('.partial-'+backup.name)
    move(backup, partial)
    discard(partial)


def recover(project):
    """Finish or undo what an earlier run was doing when it was stopped."""
    for stage in sorted(project.glob('.import-*')):
        if not (stage/PENDING).is_file():
            continue
        try:
            finish_publish(project, stage)
            print('Finished moving the previous import into place.', flush=True)
        except (ValueError, FileNotFoundError) as error:
            # Somebody deleted part of it. It must not stop every later run.
            print(f'Cannot finish the previous import: {error}', flush=True)
            (stage/PENDING).unlink()
    backups = project/'.backups'
    for backup in sorted(backups.glob(SCRIPTS+'*')):
        restore_scripts(project, backup)
    previous = sorted(backups.glob('app-*'))
    if previous and not (project/'app').exists():
        move(previous[-1], project/'app')


def remove_leftovers(project):
    """Delete what stopped runs left behind. Call it after recover, with the lock held."""
    tools, backups = project/'.tools', project/'.backups'
    found = [*project.glob('.import-*'), *project.glob('.publish-*'), *tools.glob('.stage-*'),
             *backups.glob('.partial-*'), *backups.glob('app-*'),
             # A stopped key prompt can leave a copy of the key.
             *project.glob('.table-format.*'),
             # Names used by earlier versions of setup.
             *tools.glob('previous-venv-*'),
             *(path for path in tools.glob('node-*') if re.fullmatch(r'node-[a-z0-9_]{8}', path.name)),
             project/'viewer/bin', project/'viewer/obj', project/'.setup-state.json',
             *(project/'.import').glob('*.part'), *(project/'Assets/video').glob('*.part')]
    found = [path for path in found if path.exists()]
    if any(path.parent == project and path.name.startswith('.import-') for path in found):
        print('Removing temporary files of an earlier import', flush=True)
    kept = [str(path) for path in found if not discard(path)]
    if kept:
        print('Some temporary files are still in use and will be removed next time:\n  '+'\n  '.join(kept), flush=True)
    remove_empty(backups)


def remove_downloads(project):
    """Setup only needs these to unpack the tools. What a rebuild needs stays, so it works offline."""
    tools = project/'.tools'
    for path in (tools/'downloads', tools/'cache', tools/'uv-install.ps1', tools/'uv-install.sh'):
        discard(path)
    remove_empty(project/'.backups')


def remove_empty(folder):
    try:
        folder.rmdir()
    except OSError:
        pass
