"""Convert a readable ExcelDB replacement or a version 1 archive into a native pack."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import hashlib
from itertools import zip_longest
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
import zipfile

import fan_dialogs
import fan_items
import fan_labels
import fan_momotalk
import fan_names
import fan_profiles
import fan_subtitles
from fan_translations.archives import replacement_tables
from fan_translations.files import save_index, write_json, write_table
from fan_translations.models import EXCELDB, OFFICIAL
from fan_translations.paths import IMPORTS, PACKS, ROOT, valid_pack_id
from fan_translations.scenario_rows import COLUMNS, add_checksum, archived_rows, has_text, row_key
from fan_translations.tables import CHAT, DIALOG, PROFILE, SCENARIO, SPOKEN, SUBTITLES, raw_fields
from scenario_matching import INDEX
from translation_source import build

TABLES = (SCENARIO, CHAT, PROFILE, 'Localize', 'LocalizeEtc', 'ScenarioCharacterName', *DIALOG)


def open_source(stack, path, destination):
    if not zipfile.is_zipfile(path):
        if not path.is_file():
            raise ValueError(f'Expected a readable database or source archive: {path}')
        with path.open('rb') as stream:
            if stream.read(16) != b'SQLite format 3\0':
                raise ValueError('Expected readable SQLite or a version 1 replacement ZIP. Protected files are unsupported.')
        if destination.exists():
            raise ValueError(f'{destination} already exists. Use that ZIP as input or choose a new ID.')
        print(f'Preserving all tables in {destination}', flush=True)
        build(path, destination)
        path = destination
    archive = stack.enter_context(zipfile.ZipFile(path))
    tables = replacement_tables(archive, TABLES)
    if SCENARIO not in tables:
        raise ValueError('No ScenarioScript table. The archive can still be kept for future features.')
    return tables


def records(table, skipped):
    if table.name == SCENARIO:
        return (((group, line, branch), {'Text': texts}) for group, line, branch, texts in archived_rows(table))
    return raw_fields(table, skipped)


def convert(folder, source, baseline, column):
    totals, skipped, signatures = Counter(), Counter(), {}
    row_index = defaultdict(list)
    conflicts = []
    refs = folder / 'Reference'
    refs.mkdir()
    for name in TABLES:
        if name not in source:
            continue
        if not source[name].is_raw:
            if name == SCENARIO:
                raise ValueError('Unsupported ScenarioScript schema')
            skipped[name] = source[name].info['rows']
            continue
        if baseline is not None and name not in baseline:
            raise ValueError(f'Missing {name} in baseline')
        current = records(source[name], skipped)
        if baseline is None:
            pairs = ((item, None) for item in current)
        else:
            pairs = zip_longest(current, records(baseline[name], Counter()))
        groups = defaultdict(dict)
        keys = {}
        for item, original in pairs:
            if baseline is not None and (not item or not original or item[0] != original[0]):
                raise ValueError(f'Baseline row mismatch in {name}. Supply the same game build.')
            key, values = item
            if name == SCENARIO:
                group, line, branch = key
                if has_text(values['Text']):
                    add_checksum(signatures, group, line, branch, values['Text']['ko'])
                    row_index[group].append(row_key(line, branch, values['Text']['ko'], values['Text']))
            for field, variants in values.items():
                text = variants[column]
                if original:
                    clean = original[1][field]
                    if variants['ko'] != clean['ko']:
                        raise ValueError(f'Baseline source mismatch in {name} at {key}')
                    if text == clean[column]:
                        continue
                if not text.strip():
                    continue
                if name == SCENARIO:
                    file, label = f'ScenarioScript/{group}', f'{group}-{line}'
                elif name == CHAT:
                    file, label = f'AcademyMessangerExcel/{key[0]}', f'{key[1]}-{key[2]}'
                elif name in DIALOG:
                    file, label = name + 'Excel', str(key[0])
                    keys[label] = key[1:]
                else:
                    file, label = name + 'Excel', f'{key[0]}-{field}'
                if label in groups[file]:
                    if groups[file][label] != text:
                        conflicts.append(dict(table=name, key=label, alternative=text))
                    continue
                groups[file][label] = text
                totals[name] += 1
        for file, entries in groups.items():
            write_table(folder / (file + '.toml'), entries)
        if keys:
            columns = [c for c in source[name].info['columns'] if c != 'Bytes']
            write_json(refs / (name + '.json'), dict(columns=columns, keys=keys))
        print(f'{name}: {totals[name]} fields, {skipped[name]} raw-only rows', flush=True)
    archive = source[SCENARIO].archive
    if CHAT in source or PROFILE in source:
        fan_momotalk.save(refs, fan_momotalk.archive_index(archive, column))
        fan_profiles.save_archive(refs, archive)
    if 'ScenarioCharacterName' in source or 'LocalizeEtc' in source:
        save_index(refs / fan_names.INDEX, fan_names.archive_index(archive, column))
    if 'Localize' in source:
        save_index(refs / fan_labels.INDEX, fan_labels.archive_index(archive, column))
    if 'LocalizeEtc' in source:
        save_index(refs / fan_items.INDEX, fan_items.archive_index(archive, column))
    if SPOKEN in source:
        save_index(refs / fan_dialogs.INDEX, fan_dialogs.archive_index(archive, column))
    if not source.keys().isdisjoint(SUBTITLES):
        save_index(refs / fan_subtitles.INDEX, fan_subtitles.archive_index(archive, column))
    save_index(refs / INDEX, row_index)
    write_json(refs / 'source-groups.json', {k: v.hexdigest() for k, v in signatures.items()})
    if conflicts:
        print(f'{len(conflicts)} conflicting fields. First value retained. See Reference/conversion.json.')
    write_json(refs / 'conversion.json', dict(fields=totals, rawOnly=skipped, conflicts=conflicts,
                                              absent=[name for name in TABLES if name not in source]))
    if not any(totals[n] for n in (SCENARIO, 'Localize', 'LocalizeEtc', 'ScenarioCharacterName')):
        raise ValueError('No playable scenario text in this selection. The source archive remains available.')


def install(args, root=ROOT):
    if not valid_pack_id(args.id):
        raise ValueError('Use a lowercase pack ID with letters, digits, hyphens or underscores')
    target = root / 'Packs' / args.id
    if target.exists():
        raise ValueError(f'{target} exists. Choose a new ID to preserve your edits.')
    print(f'Importing ExcelDB replacement {args.id}...', flush=True)
    manifest = dict(formatVersion=1, id=args.id, name=args.name or args.id,
                    language=args.language or args.column, fallback=args.fallback or args.column,
                    source=EXCELDB, column=args.column, changesOnly=bool(args.baseline))
    for field in ('language', 'name'):
        if not 1 <= len(manifest[field].strip()) <= 100:
            raise ValueError(f'Invalid {field}')
    target.parent.mkdir(parents=True, exist_ok=True)
    imports = root / 'Imports'
    with ExitStack() as stack:
        source = open_source(stack, args.source, imports / (args.id + '.zip'))
        baseline = None
        if args.baseline:
            baseline = open_source(stack, args.baseline, imports / (args.id + '-baseline.zip'))
        # Publish only a complete pack. Never copy a source DB into Packs or Cache.
        with tempfile.TemporaryDirectory(dir=root) as temp:
            folder = Path(temp) / args.id
            folder.mkdir()
            convert(folder, source, baseline, args.column)
            write_json(folder / 'manifest.json', manifest)
            folder.rename(target)
    print(f'Installed {target}.', flush=True)


CONVERSION_ERRORS = (OSError, sqlite3.Error, ValueError, KeyError, TypeError, zipfile.BadZipFile)


def discover(folders=None, updates=None):
    # The offline converter takes a snapshot before publishing the editable pack.
    sources = {}
    failed = False
    for path in sorted(IMPORTS.rglob('*')):
        if path.suffix.lower() != '.db' or not path.is_file():
            continue
        relative = path.relative_to(IMPORTS).with_suffix('')
        if relative.name.lower() == 'exceldb' and len(relative.parts) > 1:
            relative = relative.parent
        slug = re.sub('[^a-z0-9_-]+', '-', '-'.join(relative.parts).lower()).strip('-_')
        if not slug or len(slug) > 64:
            slug = 'db-' + hashlib.sha256(str(relative).encode()).hexdigest()[:16]
        sources.setdefault(slug, []).append(path)
    for slug, paths in sources.items():
        if folders is not None and len(paths) == 1:
            path = paths[0]
            folders[EXCELDB, slug] = path.stem if path.parent == IMPORTS else path.parent.name
        if not (PACKS / slug).exists() and (IMPORTS / (slug + '.zip')).exists():
            continue
        if len(paths) > 1:
            print(f'Ambiguous ExcelDB ID {slug}. Rename the input folders.', file=sys.stderr)
            failed = True
            continue
        args = argparse.Namespace(source=paths[0], id=slug, name=slug, language=None,
                                  column='en', fallback='en', baseline=None)
        try:
            if not (PACKS / slug).exists():
                install(args)
            if updates:
                def rebuild(stage, meta):
                    args.column = meta.get('column', 'en')
                    install(args, root=stage)

                updates.check(slug, EXCELDB, [('db', args.source, None)], rebuild)
        except CONVERSION_ERRORS as error:
            print(f'{paths[0]}: {error}', file=sys.stderr)
            failed = True
    return failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Readable SQLite file or version 1 replacement ZIP')
    parser.add_argument('id', help='Unique folder ID, e.g. alice-129')
    parser.add_argument('--name', help='Display name in Settings')
    parser.add_argument('--column', choices=COLUMNS, default='en', help='Replaced text column')
    parser.add_argument('--language', help='Actual translation language, e.g. ru')
    parser.add_argument('--fallback', choices=OFFICIAL)
    parser.add_argument('--baseline', type=Path, help='Clean database or archive from the same build')
    args = parser.parse_args()
    try:
        install(args)
    except CONVERSION_ERRORS as error:
        parser.exit(1, f'Conversion failed: {error}\n')


if __name__ == '__main__':
    main()
