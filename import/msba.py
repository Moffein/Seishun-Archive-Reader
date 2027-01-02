"""Convert MSBATranslator mapped JSON into an editable Seishun Archive Reader pack."""
import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
import gzip
import json
from pathlib import Path
import re
import sys
import tempfile
import zipfile
import zlib

import fan_dialogs
import fan_items
import fan_labels
import fan_momotalk
import fan_names
import fan_profiles
import fan_subtitles
from fan_translations.archives import FORMAT, source_info, source_tables
from fan_translations.files import save_index, write_json, write_table
from fan_translations.models import MSBA, OFFICIAL
from fan_translations.paths import IMPORTS, PACKS, ROOT, any_case, valid_pack_id
from fan_translations.scenario_rows import add_checksum, has_text, row_key
from fan_translations.tables import CHAT, SCENARIO as SCRIPT, SPOKEN, SUBTITLES, localized
from flatbuffer import rows
from scenario_matching import INDEX

GZIP = 'patch_data.json.gz'
ERRORS = (OSError, ValueError, KeyError, TypeError, EOFError, zlib.error, zipfile.BadZipFile)


def locate(path):
    if path.is_file() and path.name.endswith('.json.gz'):
        return path
    for base in (path, any_case(path, 'Translation')):
        for folder in (any_case(base, 'Mapped'), base):
            if (folder / 'ScenarioScript.json').is_file():
                return folder
        if (base / GZIP).is_file():
            return base / GZIP
    raise ValueError('Expected an MSBA Mapped folder or patch_data.json.gz')


def tables(source):
    if source.is_dir():
        for file in sorted(source.glob('*.json')):
            yield file.stem, json.loads(file.read_bytes())
    else:
        with gzip.open(source, 'rb') as stream:
            limit = 128 * 1024 * 1024
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise ValueError('MSBA data exceeds 128 MiB. Use the Mapped folder instead.')
        data = json.loads(raw)
        del raw
        if not isinstance(data, dict):
            raise ValueError('Expected MSBA table dictionary')
        for key, table in data.items():
            if key.endswith('ExcelTable'):
                yield key.removesuffix('ExcelTable'), table


def script_rows(archive):
    if archive is None:
        positions = Counter()
        for row in rows(Path('.import/ScenarioScript.bin')):
            group = row.int64(1)
            positions[group] += 1
            yield group, positions[group], row.int32(2), localized(row, 9)
        return
    if source_info(archive)['formatVersion'] != FORMAT:
        raise ValueError('Unsupported reference ZIP')
    for table in source_tables(archive):
        if table.name == SCRIPT:
            if table.info.get('unparsed'):
                raise ValueError('Incomplete scenario reference')
            for row in table.indexed():
                yield row['group'], row['line'], row['branch'], row['text']
            return
    raise ValueError('Missing ScenarioScript reference')


def scenarios(folder, entries, archive):
    # MSBA counts zero-based raw rows, including commands which produce no step.
    groups = defaultdict(dict)
    for key, value in entries.items():
        if not re.fullmatch('[1-9][0-9]{0,17}_[0-9]{1,8}', key) or not isinstance(value, str):
            raise ValueError(f'Invalid scenario key or text: {key}')
        group, offset = map(int, key.split('_'))
        if offset + 1 in groups[group] or len(value) > 65536:
            raise ValueError(f'Duplicate or oversized row: {key}')
        if value.strip():
            groups[group][offset + 1] = value
    if not groups:
        raise ValueError('No MSBA scenario text')
    signatures, index = {}, defaultdict(list)
    for group, line, branch, texts in script_rows(archive):
        if group not in groups or not has_text(texts):
            continue
        add_checksum(signatures, group, line, branch, texts['ko'])
        index[group].append(row_key(line, branch, texts['ko'], texts))
    refs = folder / 'Reference'
    write_json(refs / 'source-groups.json', {k: v.hexdigest() for k, v in signatures.items()})
    save_index(refs / INDEX, index)
    missing = {}
    for group, lines in groups.items():
        absent = lines.keys() - {r[0] for r in index[group]}
        if absent:
            missing[group] = sorted(absent)
        write_table(folder / 'ScenarioScript' / f'{group}.toml',
                    {f'{group}-{line}': text for line, text in lines.items()})
    return missing


def messages(folder, entries, index):
    students = {}
    for key, row in index.items():
        if key.count('-') == 2 and row:
            student, group, message = map(int, key.split('-'))
            pair = group, message
            students[pair] = None if pair in students else student
    chats = defaultdict(dict)
    pending = {}
    for key, value in entries.items():
        if not re.fullmatch('[0-9]+_[0-9]+', key) or not isinstance(value, str):
            raise ValueError(f'Invalid message: {key}')
        group, message = map(int, key.split('_'))
        student = students.get((group, message))
        if student is None:
            pending[key] = value
        else:
            chats[student][f'{group}-{message}'] = value
    for student, lines in chats.items():
        write_table(folder / 'AcademyMessangerExcel' / f'{student}.toml', lines)
    if pending:
        write_json(folder / 'Reference' / 'unmapped-messages.json', pending)
    return len(pending)


def mapped_fields(entries):
    result = {}
    for key, value in entries.items():
        if not re.fullmatch('[0-9]+(?:_[0-9]+)*', key):
            raise ValueError(f'Invalid MSBA ID: {key}')
        if isinstance(value, str):
            result[key + '-Text'] = value
            continue
        if not isinstance(value, dict):
            raise ValueError(f'Expected fields at {key}')
        for field, text in value.items():
            if not re.fullmatch('[A-Za-z][A-Za-z0-9_]*', field) or not isinstance(text, str):
                raise ValueError(f'Invalid MSBA field: {key}/{field}')
            name = re.sub('(?:En|EN)$', '', field)
            name = {'Nickname': 'Club', 'CharHeight': 'Height'}.get(name, name)
            result[f'{key}-{name}'] = text
    return result


def install(source, pack_id='msba', name=None, language='ru', fallback='en', reference=None, root=ROOT):
    if not valid_pack_id(pack_id):
        raise ValueError('Invalid pack ID')
    name = name or ('MSBA' if pack_id == 'msba' else f'MSBA ({pack_id})')
    if not 1 <= len(name.strip()) <= 100 or not 1 <= len(language.strip()) <= 100:
        raise ValueError('Invalid pack name or language')
    target = root / 'Packs' / pack_id
    if target.exists():
        raise ValueError(f'{target} already exists. Use a different ID to preserve edits.')
    print(f'Importing MSBA translation {pack_id}...', flush=True)
    source = locate(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    reader = zipfile.ZipFile(reference) if reference else nullcontext()
    with reader as archive, tempfile.TemporaryDirectory(dir=root) as temp:
        folder = Path(temp) / pack_id
        refs = folder / 'Reference'
        refs.mkdir(parents=True)
        counts = {}
        momo = None
        report = dict(tables=counts, reference='archive' if archive else 'installed')
        for table, entries in tables(source):
            if not re.fullmatch('[A-Za-z][A-Za-z0-9_]*', table) or not isinstance(entries, dict):
                raise ValueError(f'Invalid table: {table}')
            counts[table] = len(entries)
            fields = mapped_fields(entries) if table not in (SCRIPT, CHAT) else {}
            profile = table == 'LocalizeCharProfile' and any(
                key.partition('-')[2] in fan_momotalk.FIELDS for key in fields)
            if momo is None and (table == CHAT or profile):
                if archive:
                    momo = fan_momotalk.archive_index(archive)
                    fan_profiles.save_archive(refs, archive)
                else:
                    momo = fan_momotalk.installed()
                fan_momotalk.save(refs, momo)
            if table == SCRIPT:
                report['unresolved'] = scenarios(folder, entries, archive)
            elif table == CHAT:
                report['unmappedMessages'] = messages(folder, entries, momo)
            else:
                write_table(folder / f'{table}Excel.toml', fields)
        if archive and ('ScenarioCharacterName' in counts or 'LocalizeEtc' in counts):
            names = fan_names.archive_index(archive)
            if any(names.values()):
                save_index(refs / fan_names.INDEX, names)
        if archive and 'Localize' in counts:
            labels = fan_labels.archive_index(archive)
            if labels:
                save_index(refs / fan_labels.INDEX, labels)
        if archive and 'LocalizeEtc' in counts:
            items = fan_items.archive_index(archive)
            if items['descriptions']:
                save_index(refs / fan_items.INDEX, items)
        if archive and SPOKEN in counts:
            dialogs = fan_dialogs.archive_index(archive, source=MSBA)
            if dialogs:
                save_index(refs / fan_dialogs.INDEX, dialogs)
        if archive and not counts.keys().isdisjoint(SUBTITLES):
            subtitles = fan_subtitles.archive_index(archive, source=MSBA)
            if subtitles:
                save_index(refs / fan_subtitles.INDEX, subtitles)
        if SCRIPT not in counts:
            raise ValueError('Missing ScenarioScript table')
        write_json(refs / 'conversion.json', report)
        write_json(folder / 'manifest.json', dict(formatVersion=1, id=pack_id, name=name, source=MSBA,
                                                   language=language, column='en', fallback=fallback))
        folder.rename(target)
    unresolved = sum(map(len, report['unresolved'].values()))
    print(f"Installed {name}: {counts[SCRIPT]} scenario entries, {len(counts)} tables, "
          f"{unresolved} without reference.", flush=True)


def discover(folders=None, updates=None):
    candidates = defaultdict(list)
    for path in sorted(IMPORTS.rglob('*')):
        if path.name == 'ScenarioScript.json' and path.parent.name.lower() == 'mapped':
            base = path.parent.parent
        elif path.name == GZIP:
            base = path.parent
        else:
            continue
        if base.name.lower() == 'translation' and base != IMPORTS:
            base = base.parent
        key = '-'.join(base.relative_to(IMPORTS).parts).lower()
        slug = re.sub('[^a-z0-9_-]+', '-', key).strip('-_') or 'msba'
        candidates[slug].append(base)
    failed = False
    for slug, bases in candidates.items():
        if folders is not None and len(set(bases)) == 1 and bases[0] != IMPORTS:
            folders[MSBA, slug] = bases[0].name
        if updates is None and (PACKS / slug).exists():
            continue
        try:
            if len(set(bases)) != 1:
                raise ValueError(f'Ambiguous pack ID: {slug}')
            if not (PACKS / slug).exists():
                install(bases[0], slug)
            if updates:
                source = locate(bases[0])
                inputs = [(MSBA, source, '*.json' if source.is_dir() else None)]
                updates.check(slug, MSBA, inputs,
                              lambda stage, meta: install(bases[0], slug, root=stage))
        except ERRORS as error:
            print(f'MSBA {slug}: {error}', file=sys.stderr)
            failed = True
    return failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('id', nargs='?', default='msba')
    parser.add_argument('--name')
    parser.add_argument('--language', default='ru')
    parser.add_argument('--fallback', choices=OFFICIAL, default='en')
    parser.add_argument('--reference', type=Path, help='version 1 source ZIP matching the translation build')
    args = parser.parse_args()
    try:
        install(args.source, args.id, args.name, args.language, args.fallback, args.reference)
    except ERRORS as error:
        parser.exit(1, f'MSBA import failed: {error}\n')


if __name__ == '__main__':
    main()
