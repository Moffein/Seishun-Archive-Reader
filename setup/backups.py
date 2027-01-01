"""List the copies of earlier libraries and delete the ones the user picks."""
from datetime import datetime
import re
import sys

from recovery import discard, move, remove_empty

KINDS = {'Assets': 'library', 'import': 'source tables', 'live': 'animated scenes', 'scripts': 'story scripts'}
NAME = re.compile(r'(Assets|import|live|scripts)-(\d+)(?:-2)*')


def find_backups(project):
    """Newest first. The library and its source tables from one import belong together."""
    found = {}
    for path in (project/'.backups').glob('*'):
        if path.is_dir() and (match := NAME.fullmatch(path.name)):
            found.setdefault(int(match[2]), []).append(path)
    return [(stamp, sorted(found[stamp])) for stamp in sorted(found, reverse=True)]


def size(folder):
    total = 0
    for path in folder.rglob('*'):
        try:
            total += path.stat().st_size if path.is_file() else 0
        except OSError:
            pass
    return total


def day(seconds):
    return datetime.fromtimestamp(seconds).strftime('%Y-%m-%d %H:%M')


def describe(stamp, paths):
    kinds = [kind for kind in KINDS if any(path.name.startswith(kind+'-') for path in paths)]
    text = f'replaced {day(stamp/1e9)}, '+' and '.join(KINDS[kind] for kind in kinds)
    for path in paths:
        if (path/'library.json').is_file():
            text = f'imported {day((path/"library.json").stat().st_mtime)}, {text}'
            break
    return text


def readable(count):
    return f'{count/1024**3:.1f} GiB' if count >= 1024**3 else f'{count/1024**2:.1f} MiB'


def parse(answer, count):
    """The chosen positions. Nothing is chosen unless the whole answer makes sense."""
    words = answer.lower().replace(',', ' ').split()
    if words == ['all']:
        return list(range(count))
    if words in ([], ['none']):
        return []
    if not all(re.fullmatch('[0-9]+', word) and 1 <= int(word) <= count for word in words):
        raise ValueError(f'Enter numbers from 1 to {count}, "all", or nothing.')
    return sorted({int(word)-1 for word in words})


def choose(sizes):
    while True:
        answer = input('Backups to delete (such as 1 3), "all", or Enter to keep everything: ')
        try:
            chosen = parse(answer, len(sizes))
        except ValueError as error:
            print(error, flush=True)
            continue
        if not chosen:
            return []
        numbers = ', '.join(str(index+1) for index in chosen)
        total = readable(sum(sizes[index] for index in chosen))
        if input(f'Permanently delete {numbers} ({total})? [y/N]: ').strip().lower() in ('y', 'yes'):
            return chosen


def delete(paths):
    """Renamed first, so that an interrupted deletion never leaves half a backup in the list."""
    for path in paths:
        aside = path.with_name('.partial-'+path.name)
        try:
            move(path, aside)
        except OSError as error:
            print(f'Could not delete {path}: {error}', flush=True)
            continue
        if not discard(aside):
            print(f'Some files of {path.name} are in use. Setup removes them next time.', flush=True)


def offer_backups(project):
    backups = find_backups(project)
    if not backups:
        return False
    print('\nBackups of earlier libraries:', flush=True)
    sizes = [sum(map(size, paths)) for _, paths in backups]
    for number, ((stamp, paths), count) in enumerate(zip(backups, sizes), 1):
        print(f'  {number}. {describe(stamp, paths)}, {readable(count)}', flush=True)
    if not sys.stdin.isatty():
        print('Run setup with --backups in a terminal to delete them.', flush=True)
        return True
    print('A game update can remove content, so an old library may be impossible to import again.\n'
          'You can keep them for now and return to this list with --backups.', flush=True)
    try:
        chosen = choose(sizes)
    except (EOFError, KeyboardInterrupt):
        print(flush=True)
        chosen = []
    if not chosen:
        print('All backups were kept.', flush=True)
        return True
    for index in chosen:
        delete(backups[index][1])
    remove_empty(project/'.backups')
    print(f'Backups left: {len(find_backups(project))}', flush=True)
    return True
