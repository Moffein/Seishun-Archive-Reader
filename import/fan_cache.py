"""Decide which packs are out of date, and remove caches of deleted packs."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from fan_translations.files import read_json, replace_json
from fan_translations.paths import CACHE, PACKS, source_archive
import ui_keys

STATE = CACHE / '.startup'
# Code that affects a compiled pack. Converters are left out, since they run only for new sources.
CODE = ('decagrammaton*.py', 'fan_*.py', 'fan_translations/*.py', 'flatbuffer.py',
        'scenario_matching.py', 'translation_packs.py', 'ui_keys.py')


def library_signature():
    """Hash the shared library once per run. A missing optional file is distinct from an empty one."""
    result = {}
    for name in Path(__file__).with_name('fan-library-inputs.txt').read_text('utf8').splitlines():
        try:
            with Path(name).open('rb') as stream:
                result[name] = hashlib.file_digest(stream, 'sha256').hexdigest().upper()
        except FileNotFoundError:
            if name == 'Assets/library.json':
                raise
            result[name] = None
    return result


def stamp(file):
    """Describe a file by size and time. Fast, but a rewritten file looks changed."""
    try:
        info = file.stat()
    except FileNotFoundError:
        return None
    return [info.st_size, info.st_mtime_ns]


def digest(file):
    """Describe a file by its content."""
    try:
        with open(file, 'rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()
    except FileNotFoundError:
        return None


def viewer_version():
    """Identify the C# code that compiles packs. The build lists its hashes."""
    try:
        return sorted(Path('app/fan-compiler.txt').read_text('utf8').splitlines())
    except FileNotFoundError:
        return digest(Path('app/StoryViewer.dll'))  # Built before the list existed.


def game_files():
    files = [Path('Assets/library.json'), ui_keys.CONFIG, ui_keys.REFERENCES,
             Path('Assets/scenes/valentines.json'), Path('Assets/scenes/items.json')]
    for pattern in CODE:
        files.extend(sorted(Path(__file__).parent.glob(pattern)))
    files.extend(sorted(Path('.import').glob('*.bin')))
    return files


class Game:
    """Everything the packs share. Each file is described once per run.

    The describe argument is stamp or digest.
    """

    def __init__(self, signature):
        self.common = [viewer_version(), signature]
        self.known = {}

    def once(self, describe, key, action):
        if (describe, key) not in self.known:
            self.known[describe, key] = action()
        return self.known[describe, key]

    def inputs(self, describe):
        return self.once(describe, 'inputs', lambda: self.common + [
            (path.name, describe(path)) for path in game_files()])

    def scene(self, describe, key):
        return self.once(describe, key, lambda: describe(Path('Assets/scenes') / (key + '.json')))

    def all_scenes(self, describe):
        """Share one directory pass across all packs with nameplates."""
        def scan():
            try:
                with os.scandir('Assets/scenes') as entries:
                    records = [(entry.name, describe(entry)) for entry in entries
                               if entry.name.endswith('.json') and entry.name[:-5].isdecimal() and entry.is_file()]
            except FileNotFoundError:
                return None
            return hashlib.sha256(json.dumps(sorted(records)).encode()).hexdigest()
        return self.once(describe, '*', scan)


def raise_scan_error(error):
    raise error


def dependencies(groups, menus, overlay):
    """Include requested files even when missing or rejected by the viewer."""
    ids = set(map(str, groups)) | set(overlay['scenes']) | set(overlay.get('chats', {}))
    ids.update('t' + key.partition('-')[0] for key in menus.get('messages', {}))
    # Nameplates make the viewer enumerate every numeric scene, including new ones.
    if menus.get('speakers') or menus.get('clubs'):
        ids = {key for key in ids if key.startswith('t')}
        ids.add('*')
    return sorted(ids)


def fingerprint(folder, game, targets, describe):
    inputs = [('archive', describe(source_archive(folder)))]
    for base, _, files in os.walk(folder, onerror=raise_scan_error):
        for name in files:
            path = Path(base) / name
            inputs.append((path.relative_to(folder).as_posix(), describe(path)))
    for key in targets:
        if key == '*':
            inputs.append(('scenes', game.all_scenes(describe)))
        else:
            inputs.append(('scene:' + key, game.scene(describe, key)))
    return hashlib.sha256(json.dumps([game.inputs(describe), sorted(inputs)]).encode()).hexdigest()


class StartupState:
    """What each pack and its cache looked like after the last successful check.

    A record holds the inputs by time, the inputs by content, the cache and the scenes used.
    """

    def __init__(self):
        try:
            previous = read_json(STATE)
        except (ValueError, OSError):
            previous = None
        self.previous = previous if isinstance(previous, dict) else {}
        self.current = {}

    def unchanged(self, folder, game):
        """Check a pack and keep its record if nothing changed."""
        cache = CACHE / (folder.name + '.json')
        if not cache.is_file():
            return False
        previous = self.previous.get(folder.name)
        if not isinstance(previous, list) or len(previous) != 4 or not isinstance(previous[3], list):
            return False
        times, content, compiled, targets = previous
        if not all(isinstance(key, str) and re.fullmatch(r't?[0-9]+|\*', key) for key in targets):
            return False
        if compiled != stamp(cache):
            return False
        current = fingerprint(folder, game, targets, stamp)
        # An import rewrites files that did not change. Reading them is much faster than compiling.
        if times != current and content != fingerprint(folder, game, targets, digest):
            return False
        self.current[folder.name] = [current, content, compiled, targets]
        return True

    def record(self, folder, game, targets):
        """A pack without a record is retried on the next launch."""
        self.current[folder.name] = [fingerprint(folder, game, targets, stamp),
                                     fingerprint(folder, game, targets, digest),
                                     stamp(CACHE / (folder.name + '.json')), targets]

    def save(self):
        if self.current != self.previous:
            replace_json(STATE, self.current)


def prune():
    for cache in CACHE.glob('*.json'):
        if (PACKS / cache.stem).exists():
            continue
        # Only discard recognized viewer output, including pre-tracking caches.
        try:
            data = read_json(cache)
            if isinstance(data, dict) and data.get('id') == cache.stem and isinstance(data.get('scenes'), dict):
                cache.unlink()
                (CACHE / 'Reports' / cache.name).unlink(missing_ok=True)
                print(f'{cache.stem}: removed obsolete translation cache')
        except (ValueError, OSError) as error:
            print(f'Cannot clean {cache}: {error}', file=sys.stderr)
