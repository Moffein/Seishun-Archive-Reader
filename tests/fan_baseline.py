"""Convert real community packs in a separate workspace and compare the results.

Run it once per version of the code, with the same inputs, then compare both results:

  python -B tests/fan_baseline.py run --game <folder> --out <new folder> [sources]
  python -B tests/fan_baseline.py compare <before>/first <after>/first

--game is a folder holding .import, Assets and app (a built viewer). --app selects another
viewer build and --code another checkout. Sources, each optional:

  --msba <Translation folder>   --exceldb <ExcelDB.db>   --decagrammaton <folder>

Only the English Decagrammaton branch and its references are used. Everything is copied
to --out first, so the game data, the sources and UserAssets are never written to.
The results contain game text. Keep them out of the repository.
"""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import time
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DATA = Path('UserAssets/Translations')
# Describes the build, not the translation.
METADATA = ('importFolder', 'librarySignature')
MISSING = object()


def read(path):
    """Parse known formats, so key order and compression never count as a change."""
    data = path.read_bytes()
    try:
        if path.name.endswith('.json.gz'):
            return json.loads(gzip.decompress(data))
        if path.suffix == '.json':
            return json.loads(data)
        if path.suffix == '.toml':
            return tomllib.loads(data.decode('utf-8-sig'))
    except (ValueError, OSError, EOFError):
        pass
    return hashlib.sha256(data).hexdigest()


def differences(before, after, path=()):
    """Yield (path, before, after) for every differing value."""
    if isinstance(before, dict) and isinstance(after, dict):
        for key in sorted(before.keys() | after.keys()):
            yield from differences(before.get(key, MISSING), after.get(key, MISSING), (*path, key))
    elif isinstance(before, list) and isinstance(after, list) and len(before) == len(after):
        for index, pair in enumerate(zip(before, after)):
            yield from differences(*pair, (*path, index))
    elif type(before) is not type(after) or before != after:
        yield path, before, after


def unordered(value):
    """Report lists are sets of rows. Their order carries no meaning."""
    if isinstance(value, dict):
        return {key: unordered(item) for key, item in value.items()}
    if isinstance(value, list):
        return sorted(map(unordered, value), key=lambda item: json.dumps(item, sort_keys=True))
    return value


def load(folder):
    """Load a result, or an installed Translations folder, as {area: {name: value}}."""
    folder = Path(folder)
    if not (folder / 'Cache').is_dir():
        raise SystemExit(f'{folder} has no Cache folder')
    caches, metadata = {}, {}
    for path in sorted((folder / 'Cache').glob('*.json')):
        data = read(path)
        if not isinstance(data, dict):
            raise SystemExit(f'{path} is not a translation cache')
        metadata[path.stem] = {key: data.pop(key, None) for key in METADATA}
        caches[path.stem] = data
    reports = {path.stem: unordered(read(path)) for path in sorted((folder / 'Cache/Reports').glob('*.json'))}
    # Paths only. Parsing thousands of identical files would take minutes.
    packs = {}
    for path in sorted((folder / 'Packs').rglob('*')):
        if path.is_file():
            relative = path.relative_to(folder / 'Packs')
            packs.setdefault(relative.parts[0], {})[relative.relative_to(relative.parts[0]).as_posix()] = path
    listing = folder / 'archives.json'
    archives = read(listing) if listing.exists() else archive_contents(folder / 'Imports')
    return {'cache': caches, 'report': reports, 'pack files': packs, 'source ZIP': archives,
            'metadata': metadata}


def changed_files(before, after):
    """Parse only the pack files whose bytes differ."""
    result = {}, {}
    for name in before.keys() | after.keys():
        paths = before.get(name), after.get(name)
        if all(paths) and paths[0].read_bytes() == paths[1].read_bytes():
            continue
        for path, files in zip(paths, result):
            if path:
                files[name] = data = read(path)
                if path.name == 'community-source.json' and isinstance(data, dict):
                    data.pop('stamp', None)  # File times of the source copy.
    return result


def archive_contents(folder):
    result = {}
    for path in sorted(folder.glob('*.zip')):
        with zipfile.ZipFile(path) as archive:
            result[path.stem] = {item.filename: [item.file_size, item.CRC] for item in archive.infolist()}
    return result


def compare(before, after, samples=10, values=False):
    """Print differences by pack. Metadata is shown, but does not count."""
    old, new = load(before), load(after)
    if not old['cache']:
        raise SystemExit(f'{before} has no packs to compare')
    changed = False
    for area in old:
        for name in sorted(old[area].keys() | new[area].keys()):
            groups = {}
            pair = old[area].get(name, MISSING), new[area].get(name, MISSING)
            if area == 'pack files' and MISSING not in pair:
                pair = changed_files(*pair)
            for item in differences(*pair):
                groups.setdefault(item[0][0] if item[0] else 'everything', []).append(item)
            if not groups:
                size = len(old[area][name].get('scenes', ())) if area == 'cache' else None
                print(f'same     {area:10} {name}' + (f' ({size} scenes)' if size is not None else ''))
                continue
            changed |= area != 'metadata'
            print(f'{"note" if area == "metadata" else "CHANGED":8} {area:10} {name}')
            for group, items in groups.items():
                added = sum(item[1] is MISSING for item in items)
                removed = sum(item[2] is MISSING for item in items)
                print(f'           {group}: {added} added, {removed} removed, '
                      f'{len(items) - added - removed} different')
                for path, was, now in items[:samples]:
                    line = '/'.join(map(str, path)) or name
                    if values:
                        show = [('(none)' if v is MISSING else json.dumps(v, ensure_ascii=False, default=str)[:160])
                                for v in (was, now)]
                        line += f'\n                 {show[0]}\n              -> {show[1]}'
                    print('             ' + line)
                if len(items) > samples:
                    print(f'             and {len(items) - samples} more')
    print('Results differ.' if changed else 'Results are identical.')
    return changed


def digest(paths, base):
    result = hashlib.sha256()
    for path in sorted(paths):
        result.update(path.relative_to(base).as_posix().encode() + b'\0')
        with path.open('rb') as stream:
            result.update(hashlib.file_digest(stream, 'sha256').digest())
    return result.hexdigest()


def prepare(args, work):
    """Copy the inputs and return their checksums."""
    game = args.game.resolve()
    app = (args.app or game / 'app').resolve()
    for path in (game / '.import/ScenarioScript.bin', game / 'Assets/library.json', game / 'Assets/scenes',
                 app / 'StoryViewer.dll', args.code / 'import/translation_packs.py'):
        if not path.exists():
            raise SystemExit(f'Missing {path}')
    work.mkdir(parents=True)
    shutil.copytree(args.code / 'import', work / 'import', ignore=shutil.ignore_patterns('node_modules', '__pycache__'))
    shutil.copytree(app, work / 'app')
    (work / '.import').mkdir()
    tables = [path for path in (game / '.import').iterdir() if path.is_file()]
    for path in tables:
        shutil.copyfile(path, work / '.import' / path.name)
    # The compiler only checks whether artwork and music exist, so empty files are enough.
    for path in (game / 'Assets').rglob('*'):
        relative = path.relative_to(game / 'Assets')
        if path.is_file():
            target = work / 'Assets' / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if relative.parts[0] == 'scenes' or len(relative.parts) == 1:
                shutil.copyfile(path, target)
            else:
                target.touch()
    scenes = [path for path in (work / 'Assets/scenes').rglob('*') if path.is_file()]
    inputs = dict(tables=digest(tables, game / '.import'), scenes=digest(scenes, work / 'Assets/scenes'),
                  viewer=digest([app / 'StoryViewer.dll'], app))

    imports = work / DATA / 'Imports'
    imports.mkdir(parents=True)
    if args.exceldb:
        target = imports / 'tl2tj-1-29-arisu/ExcelDB.db'
        target.parent.mkdir()
        shutil.copyfile(args.exceldb, target)
        inputs['exceldb'] = digest([target], target.parent)
    if args.msba:
        target = imports / 'msba'
        target.mkdir()
        if (args.msba / 'Mapped').is_dir():
            shutil.copytree(args.msba / 'Mapped', target / 'Mapped')
        else:
            shutil.copyfile(args.msba / 'patch_data.json.gz', target / 'patch_data.json.gz')
        inputs['msba'] = digest([p for p in target.rglob('*') if p.is_file()], target)
    if args.decagrammaton:
        target = imports / 'decagrammaton'
        for name in ('TL-TEXT', 'RAW-TEXT-JP-Jp', 'RAW-TEXT-GL-En'):
            if name != 'RAW-TEXT-GL-En' or (args.decagrammaton / name).is_dir():
                shutil.copytree(args.decagrammaton / name, target / name)
        inputs['decagrammaton'] = digest([p for p in target.rglob('*') if p.is_file()], target)
    return inputs


def start(work, env, *options):
    """Run the startup import. Return seconds, peak memory in MiB (Linux only) and its output."""
    log = work.parent / 'last-run.txt'
    with log.open('wb') as stream:
        begin = time.perf_counter()
        process = subprocess.Popen([sys.executable, '-B', 'import/translation_packs.py', *options],
                                   cwd=work, env=env, stdout=stream, stderr=subprocess.STDOUT)
        peak = None
        if sys.platform == 'linux':
            # The largest single process, including the C# compiler.
            _, status, usage = os.wait4(process.pid, 0)
            process.returncode = os.waitstatus_to_exitcode(status)
            peak = round(usage.ru_maxrss / 1024)
        else:
            process.wait()
        seconds = time.perf_counter() - begin
    output = log.read_text('utf8', 'replace')
    if process.returncode:
        raise SystemExit(f'{output}\nImport failed with code {process.returncode}')
    return seconds, peak, output


def keep(work, target):
    data = work / DATA
    shutil.copytree(data / 'Cache', target / 'Cache')
    shutil.copytree(data / 'Packs', target / 'Packs')
    (target / 'archives.json').write_text(json.dumps(archive_contents(data / 'Imports'), indent=1), encoding='utf8')


def tool(command, cwd=None):
    try:
        return subprocess.run(command, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def measure(args):
    if not (args.msba or args.exceldb or args.decagrammaton):
        raise SystemExit('Choose at least one of --msba, --exceldb and --decagrammaton')
    out = args.out.resolve()
    if out.exists():
        raise SystemExit(f'{out} already exists')
    if out.is_relative_to(args.code.resolve()) or out.is_relative_to(args.game.resolve()):
        raise SystemExit('Choose an --out folder outside the repository and the game data')
    work = out / 'work'
    inputs = prepare(args, work)
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    rid = 'dotnet-win-x64' if os.name == 'nt' else 'dotnet-linux-x64'
    if (args.code / '.tools' / rid).is_dir():
        env['PATH'] = str((args.code / '.tools' / rid).resolve()) + os.pathsep + env.get('PATH', '')

    print('First import: conversion, references and compilation', flush=True)
    seconds, peak, output = start(work, env, '--changed')
    print(output)
    times = {'first import': [seconds]}
    memory = {'first import': peak}
    keep(work, out / 'first')

    def repeat(label, *options, before=None, expect=None):
        for _ in range(args.repeat):
            if before:
                before()
            seconds, peak, output = start(work, env, *options)
            built = output.count('Compiling fan translation')
            if built != expect:
                raise SystemExit(f'{output}\n{label}: {built} packs compiled, expected {expect}')
            times.setdefault(label, []).append(seconds)
            memory[label] = max(memory.get(label) or 0, peak) if peak else None

    packs = sorted(path for path in (work / DATA / 'Packs').iterdir() if path.is_dir())
    repeat('compile all packs', expect=len(packs))
    keep(work, out / 'rebuilt')
    repeat('unchanged startup', '--changed', expect=0)
    for pack in packs:
        file = min((pack / 'ScenarioScript').glob('*.toml'))

        def touch():
            stat = file.stat()
            os.utime(file, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10**9))

        repeat(f'only {pack.name} changed', '--changed', before=touch, expect=1)

    results = dict(
        code=tool(['git', 'rev-parse', 'HEAD'], args.code),
        modified=bool(tool(['git', 'status', '--porcelain', '--', 'import', 'viewer'], args.code)),
        python=platform.python_version(), dotnet=tool(['dotnet', '--version'], work),
        system=platform.platform(), processors=os.cpu_count(), inputs=inputs,
        seconds={name: dict(median=round(statistics.median(runs), 2), runs=[round(n, 2) for n in runs])
                 for name, runs in times.items()},
        peakMiB=memory,
        cacheBytes={path.stem: path.stat().st_size for path in sorted((out / 'first/Cache').glob('*.json'))})
    (out / 'measurements.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf8')
    print(json.dumps(results, indent=2))
    print('\nFirst import against the rebuilt caches:')
    drift = compare(out / 'first', out / 'rebuilt')
    shutil.rmtree(work)
    return drift


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    make = commands.add_parser('run', help='convert, compile and measure')
    make.add_argument('--game', type=Path, required=True)
    make.add_argument('--out', type=Path, required=True)
    make.add_argument('--code', type=Path, default=ROOT)
    make.add_argument('--app', type=Path)
    make.add_argument('--msba', type=Path)
    make.add_argument('--exceldb', type=Path)
    make.add_argument('--decagrammaton', type=Path)
    make.add_argument('--repeat', type=int, default=3)
    check = commands.add_parser('compare', help='compare two results')
    check.add_argument('before', type=Path)
    check.add_argument('after', type=Path)
    check.add_argument('--samples', type=int, default=10, help='paths shown per section')
    check.add_argument('--values', action='store_true', help='also show the differing text')
    args = parser.parse_args()
    # A redirected Windows console cannot print every translation.
    sys.stdout.reconfigure(errors='replace')
    if args.command == 'run':
        return int(measure(args))
    return int(compare(args.before, args.after, args.samples, args.values))


if __name__ == '__main__':
    sys.exit(main())
