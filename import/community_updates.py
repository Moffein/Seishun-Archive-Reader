"""Stage community releases away from live packs, archives and caches."""
from contextlib import contextmanager
import hashlib
import json
import os
import subprocess
from pathlib import Path
import re
import shutil
import sys
import tempfile

from fan_translations import models
from fan_translations.paths import valid_pack_id
from fan_translations.files import read_json, replace_json, write_json


def snapshot(inputs):
    # DirEntry.stat uses directory metadata on Windows. Avoid opening thousands
    # of unchanged TOMLs and reading whole databases on every launch.
    def files(folder, pattern):
        with os.scandir(folder) as entries:
            for entry in sorted(entries, key=lambda e: e.name):
                if entry.is_dir(follow_symlinks=False):
                    yield from files(entry.path, pattern)
                elif entry.name.endswith(pattern[1:]) and entry.is_file():
                    yield Path(entry.path), entry.stat()

    signature = hashlib.sha256()
    for label, path, pattern in inputs:
        if not path.exists():
            continue
        for file, stat in (files(path, pattern) if pattern else [(path, path.stat())]):
            relative = file.relative_to(path).as_posix() if pattern else file.name
            record = (label, relative, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
            signature.update(json.dumps(record).encode())
    return signature.hexdigest()


def digest(inputs):
    signature = hashlib.sha256()
    for label, path, pattern in inputs:
        files = sorted(path.rglob(pattern)) if pattern else [path]
        for file in files:
            if not file.is_file():
                continue
            relative = file.relative_to(path).as_posix() if pattern else file.name
            signature.update(f'{label}/{relative}'.encode('utf8') + b'\0')
            with file.open('rb') as stream:
                signature.update(hashlib.file_digest(stream, 'sha256').digest())
    return signature.hexdigest()


class RecoveryError(RuntimeError):
    """Stop refresh while any release is only partly installed."""


class RefreshRunning(RuntimeError):
    """Another process is refreshing the same translations."""


@contextmanager
def startup_lock(root):
    # A second launch must not roll back a publisher that is still running.
    # Closing the handle (including on process exit) releases the OS lock.
    pending = root / '.pending'
    pending.mkdir(exist_ok=True)
    with (pending / 'startup.lock').open('a+b') as stream:
        try:
            if os.name == 'nt':
                import msvcrt
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, PermissionError) as error:
            # What Linux and Windows report if another process holds the lock.
            raise RefreshRunning(root) from error
        except OSError as error:
            # Some network drives have no locks. Refreshing without one beats never refreshing.
            print(f'Cannot lock fan translations ({error}). Open only one viewer at a time.',
                  file=sys.stderr, flush=True)
        yield


def release_paths(slug):
    if not valid_pack_id(slug):
        raise ValueError(f'Invalid release ID: {slug}')
    cache = Path('Cache') / (slug + '.json')
    return [Path('Packs') / slug, Path('Imports') / (slug + '.zip'),
            Path('Cache/Reports') / cache.name, cache]


def rollback(root, marker):
    # Never depend on the temporary staging folder surviving an interruption.
    record = read_json(marker)
    paths = release_paths(marker.stem)
    backup = record['backup']
    originals = record['originals']
    if (not re.fullmatch(re.escape(marker.stem) + '-[a-z0-9_]+', backup)
            or not isinstance(originals, dict) or not originals
            or originals.keys() - {path.as_posix() for path in paths}
            or not all(isinstance(value, bool) for value in originals.values())):
        raise ValueError(f'Invalid update record: {marker}')
    backup = root / 'Backups' / backup
    if not backup.is_dir():
        raise ValueError(f'Missing backup: {backup}')
    for relative in reversed(paths):
        key = relative.as_posix()
        if key not in originals:
            continue
        live, saved = root / relative, backup / relative
        if originals[key] and not saved.exists():
            # Either untouched or already restored on a previous recovery pass.
            if not live.exists():
                raise ValueError(f'Missing original: {relative}')
            continue
        if live.exists():
            withdrawn = backup / 'Interrupted' / relative
            withdrawn.parent.mkdir(parents=True, exist_ok=True)
            live.rename(withdrawn)
        if originals[key]:
            saved.rename(live)
    marker.unlink()


def recover(root):
    for marker in sorted((root / '.pending').glob('*.json')):
        try:
            rollback(root, marker)
        except (OSError, ValueError, TypeError, KeyError) as error:
            raise RecoveryError(f'Cannot restore {marker.stem}, will retry next startup: {error}') from error
        print(f'{marker.stem}: restored previous translation after interrupted update', flush=True)


def publish(root, stage, slug):
    paths = [path for path in release_paths(slug) if (stage / path).exists()]
    marker = root / '.pending' / (slug + '.json')
    marker.parent.mkdir(exist_ok=True)
    if marker.exists():
        raise RecoveryError(f'{slug}: unfinished update')
    backups = root / 'Backups'
    backups.mkdir(exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix=slug + '-', dir=backups))
    originals = {path.as_posix(): (root / path).exists() for path in paths}
    # Atomic publication of the journal precedes every move. Removing it commits.
    replace_json(marker, dict(backup=backup.name, originals=originals))
    try:
        for relative in paths:
            live = root / relative
            live.parent.mkdir(parents=True, exist_ok=True)
            if originals[relative.as_posix()]:
                saved = backup / relative
                saved.parent.mkdir(parents=True, exist_ok=True)
                live.rename(saved)
            (stage / relative).rename(live)
        marker.unlink()
    except BaseException:
        recover(root)
        raise
    print(f'{slug}: previous release saved in {backup}', flush=True)


class Updates:
    def __init__(self, root, compile_candidate):
        self.root = root
        self.compile_candidate = compile_candidate
        self.published = {}

    def check(self, slug, kind, inputs, install):
        try:
            self._check(slug, kind, inputs, install)
        except (subprocess.CalledProcessError, KeyError, TypeError, EOFError) as error:
            raise ValueError(f'{slug}: cannot update translation: {error}') from error

    def _check(self, slug, kind, inputs, install):
        pack = self.root / 'Packs' / slug
        manifest = pack / 'manifest.json'
        meta = read_json(manifest)
        if not isinstance(meta, dict) or meta.get('source') != kind or meta.get('id') != slug:
            raise ValueError(f'{slug}: source conflicts with another installed pack')
        if meta.get('changesOnly'):
            return
        if kind == models.MSBA:
            conversion = pack / 'Reference/conversion.json'
            if conversion.exists() and read_json(conversion).get('reference') == 'archive':
                return

        marker = Path('Reference/community-source.json')
        path = pack / marker
        previous = read_json(path) if path.exists() else {}
        stamp = snapshot(inputs)
        if not isinstance(previous, dict):
            raise ValueError(f'Invalid source marker for {slug}')
        if previous.get('stamp') == stamp:
            return
        print(f'{slug}: checking community source files...', flush=True)
        source = digest(inputs)
        marker_data = dict(source=source, stamp=stamp)
        if not previous or previous.get('source') == source:
            # Adopt older installations without assuming they are unedited.
            path.parent.mkdir(parents=True, exist_ok=True)
            replace_json(path, marker_data)
            return

        print(f'{slug}: source changed, preparing update...', flush=True)
        with tempfile.TemporaryDirectory(dir=self.root) as temp:
            stage = Path(temp)
            for name in ('Packs', 'Imports', 'Cache'):
                (stage / name).mkdir()
            candidate = stage / 'Packs' / slug
            install(stage, meta)
            if (pack / 'Fonts').is_dir():
                shutil.copytree(pack / 'Fonts', candidate / 'Fonts', dirs_exist_ok=True)
            headings = pack / 'EventHeadings.toml'
            if headings.is_file():
                shutil.copyfile(headings, candidate / headings.name)
            shutil.copyfile(manifest, candidate / 'manifest.json')
            write_json(candidate / marker, marker_data)
            result = self.compile_candidate(candidate, stage / 'Cache')
            report = read_json(stage / 'Cache/Reports' / (slug + '.json'))
            if not (report['compiledText'] or report['compiledMessages']):
                raise ValueError(f'{slug}: no playable text in update')
            if stamp != snapshot(inputs) or source != digest(inputs):
                raise ValueError(f'{slug}: source changed during conversion')
            publish(self.root, stage, slug)
            self.published[slug] = result
