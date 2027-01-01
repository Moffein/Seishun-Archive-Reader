"""Verify speaker and student overrides against the pack's original game tables."""
from collections import defaultdict
from pathlib import Path

from flatbuffer import rows
from fan_translations.files import fingerprint, load_index, read_table, save_index
from fan_translations.matching import compatible, destinations
from fan_translations.models import EXCELDB, MSBA
from fan_translations.paths import english_source, japanese_source
from fan_translations.references import japanese_menus, load, rebuild, save
from fan_translations.tables import IDENTITY, archived_identities, identity

INDEX = 'names-v1.json.gz'
FIELDS = ('speakers', 'clubs', 'names')


def digest(field, lang, text):
    if field == 'speakers' and lang == 'ja':
        text = ''.join(text.split())
    return fingerprint(text)


def build(records, exclude=None):
    index = {field: {} for field in FIELDS}
    owners = defaultdict(set)
    for table, row in records:
        key = str(row['id'])
        if table == 'Character':
            if row['dev']:
                owners[key].add(fingerprint(f"{row['student']}:{row['dev']}"))
            continue
        for field in FIELDS:
            if field not in row:
                continue
            texts = {lang: digest(field, lang, text) for lang, text in row[field].items()
                     if lang != exclude and text.strip()}
            if field == 'names':
                links = sorted(owners.get(key, ()))
            else:
                links = [fingerprint(row['model'].lower())] if row['model'] else []
            index[field][key] = None if key in index[field] else [links, texts]
    return index


def installed():
    return build((table, identity(table, row)) for table in IDENTITY
                 for row in rows(Path('.import') / (table + '.bin')))


def archive_index(archive, exclude=None):
    return build(archived_identities(archive, IDENTITY), exclude)


def add_japanese(base, pack):
    """Preserve actor names for club-only edits and optional Global evidence."""
    folder = pack / 'Reference'
    path = folder / 'name-languages.json.gz'
    jp, en = japanese_source(base), english_source(base)
    if not jp.is_dir():
        return
    previous = load_index(path) if path.exists() else {}
    if previous and (previous.get('english') or not en.is_dir()):
        return
    saved = japanese_menus(pack)
    extra = previous.get('fields', {})
    for name, fields in [('ScenarioCharacterName', [('speakers', 'NameJP', 'NameEN'),
                                                    ('clubs', 'NicknameJP', 'NicknameEN')]),
                         ('LocalizeEtc', [('names', 'NameJp', 'NameEn')])]:
        filename = name + 'Excel.toml'
        japanese, english = read_table(jp / filename), read_table(en / filename)
        for field, js, es in fields:
            ids = set(saved.get(field, {}))
            if field == 'speakers':
                ids.update(saved.get('clubs', {}))
            for number in ids:
                value = japanese.get(f'{number}-{js}')
                if not value or value != saved.get(field, {}).get(number, value):
                    continue
                if field == 'speakers' and number not in saved.get(field, {}):
                    if japanese.get(f'{number}-NicknameJP') != saved['clubs'][number]:
                        continue
                entry = extra.setdefault(field, {}).setdefault(number, {'ja': value})
                other = english.get(f'{number}-{es}')
                if entry['ja'] == value and other and other.strip():
                    entry['en'] = other
    if extra:
        save_index(path, dict(fields=extra, english=en.is_dir()))


def japanese_index(pack, current, menus):
    # JP packs have no model/character links. Bind an identity only after
    # verifying the official name at the original ID on Global.
    raw = japanese_menus(pack)
    languages = load(pack, 'name-languages.json.gz')
    extra = languages['fields'] if languages is not None else {}
    index = load(pack, INDEX)
    if index is None:
        index = {field: {} for field in FIELDS}
    changed = False
    for field in FIELDS:
        ids = set(menus.get(field, {}))
        if field == 'speakers':
            ids.update(menus.get('clubs', {}))
        for number in ids:
            key, unsigned = str(number), str(number & 0xffffffff)
            source = extra.get(field, {}).get(unsigned, {})
            original = raw.get(field, {}).get(unsigned) or source.get('ja')
            if not original or not original.strip():
                continue
            texts = {'ja': digest(field, 'ja', original)}
            if source.get('ja') == original and source.get('en'):
                texts['en'] = fingerprint(source['en'])
            row = current[field].get(key)
            prior = index[field].get(key)
            links = prior[0] if prior else []
            if not links and compatible([[], texts], row):
                links = row[0]
            if prior != [links, texts]:
                index[field][key] = [links, texts]
                changed = True
    if changed:
        save(pack, INDEX, index)
    return index


def references(pack, manifest, current, menus, japanese, report):
    if japanese:
        return japanese_index(pack, current, menus)
    source = manifest.get('source')
    index = load(pack, INDEX)
    if index is None and source == EXCELDB:
        index = rebuild(pack, INDEX, manifest, archive_index, report, 'missingNameReference')
        return index if index is not None else {field: {} for field in FIELDS}
    if index is not None and source in (EXCELDB, MSBA):
        return index

    # Native packs add each ID from the first installed extract that has it.
    # MSBA packs converted without a reference do so once.
    if index is None:
        index = {field: {} for field in FIELDS}
    changed = False
    for field in FIELDS:
        ids = set(menus.get(field, {}))
        if field == 'speakers':
            ids.update(menus.get('clubs', {}))
        for number in ids:
            key = str(number)
            if key not in index[field] and key in current[field]:
                index[field][key] = current[field][key]
                changed = True
    if changed:
        save(pack, INDEX, index)
    return index


def apply(menus, original, current, report, japanese=False):
    excluded = report.setdefault('excludedMenu', {})
    actors = {str(n) for field in ('speakers', 'clubs') for n in menus.get(field, {})}
    speakers = destinations(original['speakers'], current['speakers'], actors)
    for field in FIELDS:
        if not menus.get(field):
            continue
        values = menus[field]
        targets = speakers
        if field == 'names':
            targets = destinations(original[field], current[field], {str(n) for n in values})
        accepted = {}
        for number, text in values.items():
            key = str(number)
            # LocalizeEtc also contains items. Preserve their existing policy
            # unless the old or new ID is actually linked to a character.
            if field == 'names':
                old = original[field].get(key)
                new = current[field].get(key)
                if old and new and not old[0] and new[0] and not japanese:
                    excluded.setdefault(field, []).append(number)
                    continue
                if not (old and old[0] or new and new[0]):
                    if not japanese or (old and new and 'ja' in old[1]
                                        and old[1]['ja'] == new[1].get('ja')):
                        accepted[number] = text
                    else:
                        excluded.setdefault(field, []).append(number)
                    continue
            dest = targets.get(key)
            if not dest or not compatible(original[field].get(key), current[field].get(dest)):
                excluded.setdefault(field, []).append(number)
                continue
            accepted[int(dest)] = text
            if dest != key:
                report.setdefault('movedNames', {}).setdefault(field, {})[key] = int(dest)
        menus[field] = accepted


def verify(pack, manifest, menus, japanese, report):
    """Return the verified names, speakers and clubs under their current IDs."""
    fields = {field: menus[field] for field in FIELDS if menus.get(field)}
    if fields:
        current = installed()
        original = references(pack, manifest, current, fields, japanese, report)
        apply(fields, original, current, report, japanese)
    return fields
