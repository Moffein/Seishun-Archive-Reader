"""Read MomoTalk text overrides. Student and message IDs never define navigation."""
from collections import defaultdict
import fan_profiles
from fan_translations.archives import source_tables
from fan_translations.files import fingerprint, read_json, read_table, replace_json, save_index
from fan_translations.matching import agrees, fingerprints, moved_destination, uncontested, unique_owners
from fan_translations.models import EXCELDB, MSBA
from fan_translations.paths import english_source, japanese_source, source_archive
from fan_translations.references import load, rebuild
from fan_translations import tables
from pathlib import Path
import re

from flatbuffer import rows

CHAT = 'AcademyMessangerExcel'
PROFILE = 'LocalizeCharProfileExcel'


def save_reference(base, pack, language):
    """Keep the source text for future Global releases, including absent students."""
    target = pack / 'Reference' / f'momo-{language}.json'
    source = (japanese_source if language == 'japanese' else english_source)(base)
    if not source.is_dir():
        return
    snapshot = {}
    names = (CHAT, PROFILE)
    if target.exists():
        if language != 'english' or not (source / PROFILE).is_dir():
            return
        snapshot = read_json(target)
        if snapshot.get('profileKeyVersion') == 1:
            return
        # Older English snapshots already contain the original chat evidence.
        names = (PROFILE,)
    for name in names:
        values = snapshot.setdefault(name, {})
        for path in (pack / 'Reference/TL-TEXT' / name).glob('*.toml'):
            if not (source / name / path.name).is_file():
                continue
            originals = read_table(source / name / path.name)
            for key in read_table(path):
                # Preserve the translation key so both sources index the same
                # field. Only the companion file uses an English suffix.
                lookup = key
                if name == PROFILE and language == 'english' and key.endswith('Jp'):
                    lookup = key[:-2] + 'En'
                text = originals.get(lookup) or originals.get(key)
                if text and text.strip():
                    values.setdefault(key, text)
    if language == 'english' and (source / PROFILE).is_dir():
        snapshot['profileKeyVersion'] = 1
    if any(snapshot.values()):
        replace_json(target, snapshot)


INDEX = 'momotalk-v1.json.gz'
# Student Info shows these. The profile in MomoTalk shows the two others.
STUDENT_FIELDS = ('FullName', 'ClubNameForGacha', 'SchoolYear', 'CharacterAge', 'Birthday', 'Height', 'Hobby',
                  'WeaponName', 'WeaponDesc', 'ProfileIntroduction')
FIELDS = ('StatusMessage', 'PersonalName', *STUDENT_FIELDS)


def add(index, key, kind, texts, exclude=None):
    # Keep duplicate IDs ambiguous. Never use the mod's own edits as evidence.
    values = fingerprints(texts, exclude)
    index[key] = None if key in index else [kind, values]


def save(folder, index):
    save_index(folder / INDEX, index)


def profile_field(key):
    """The game's own name of one field differs from the one that the tables are read with."""
    field = key.partition('-')[2]
    return 'Height' if field == 'CharHeight' else field


def installed():
    index = {}
    for row in rows(Path('.import/AcademyMessanger.bin')):
        key = f'{row.uint32(3)}-{row.uint32(1)}-{row.uint32(2)}'
        add(index, key, row.int32(4), tables.localized(row, 13))
    for row in rows(Path('.import/LocalizeCharProfile.bin')):
        # These two have kept their place in every known layout.
        values = dict(StatusMessage=tables.localized(row, 2), PersonalName=tables.localized(row, 14, 4))
        values |= tables.fields(tables.PROFILE, row) or {}
        for field in values.keys() & set(FIELDS):
            add(index, f'{row.uint32(1)}-{field}', field, values[field])
    return index


def archive_index(archive, exclude=None):
    """Read only message and profile tables from an existing source ZIP."""
    index = {}
    for table in source_tables(archive):
        if table.name == tables.CHAT:
            for row in table.indexed():
                key = f"{row['student']}-{row['group']}-{row['message']}"
                add(index, key, row['type'], row['text'], exclude)
        elif table.name == tables.PROFILE and table.is_raw:
            # Older ExcelDB archives indexed only weapon descriptions.
            for (student,), fields in tables.raw_fields(table):
                for field in FIELDS:
                    add(index, f'{student}-{field}', field, fields[field], exclude)
        elif table.name == tables.PROFILE:
            for row in table.indexed():
                for field in FIELDS:
                    if field in row:
                        add(index, f"{row['student']}-{field}", field, row[field], exclude)
    return index


def japanese_index(folder):
    index = {}
    for language, lang in [('japanese', 'ja'), ('english', 'en')]:
        path = folder / f'momo-{language}.json'
        if not path.exists():
            continue
        sources = read_json(path)
        for table_name in (CHAT, PROFILE):
            for key, text in sources.get(table_name, {}).items():
                field = None
                if table_name == PROFILE:
                    field = profile_field(key.removesuffix('Jp'))
                    if field not in FIELDS:
                        continue
                    key = key.partition('-')[0] + '-' + field
                if text.strip():
                    index.setdefault(key, [field, {}])[1][lang] = fingerprint(text)
    return index


def read_edits(folder, japanese):
    edits = {}
    for path in sorted((folder / CHAT).glob('*.toml')):
        if not re.fullmatch('[0-9]{1,10}', path.stem):
            raise ValueError(f'Invalid student ID: {path.name}')
        student = int(path.stem)
        for key, value in read_table(path).items():
            if not re.fullmatch('[0-9]{1,10}-[0-9]{1,10}', key):
                raise ValueError(f'Invalid message key: {key}')
            first, message = map(int, key.split('-'))
            if japanese and first != student:
                raise ValueError(f'Wrong student in {path.name}: {key}')
            if value.strip():
                edits[key if japanese else f'{student}-{first}-{message}'] = value
    paths = (folder / PROFILE).glob('*.toml') if japanese else [folder / (PROFILE + '.toml')]
    for path in paths:
        for key, value in read_table(path).items():
            number = key.partition('-')[0]
            field = profile_field(key.removesuffix('Jp') if japanese else key)
            if field not in FIELDS or not value.strip():
                continue
            if not re.fullmatch('[0-9]{1,10}', number):
                raise ValueError(f'Invalid profile key: {key}')
            edits[f'{number}-{field}'] = value.strip()
    return edits


def scope(key, kind, japanese):
    # JP has student-message IDs only. Global also identifies the group and role.
    return (key.split('-')[0], None) if japanese else (key.rsplit('-', 1)[0], kind)


def message_tokens(key, row, japanese):
    boundary = scope(key, row[0], japanese)
    for lang, digest in row[1].items():
        yield boundary, lang, digest


def unique_messages(index, japanese):
    return unique_owners((token, key) for key, row in index.items()
                         if row and row[0] not in FIELDS
                         for token in message_tokens(key, row, japanese))


def message_alias(key, japanese):
    student, _, rest = key.partition('-')
    if japanese and rest not in FIELDS:
        return student + '-' + rest.split('-')[1]
    return key


def match(edits, originals, current, japanese):
    lookup = unique_owners((message_alias(key, japanese), key) for key in current)

    matches = {}
    pending = []
    for key in edits:
        source = originals.get(key)
        if not source:
            continue
        kind, texts = source
        dest = lookup.get(key)
        row = current.get(dest)
        if (row and (kind is None or kind == row[0])
                and agrees(texts, row[1])):
            matches[key] = dest
        elif kind not in FIELDS and len(texts) >= 2:
            pending.append(key)

    # Follow the scenario matcher's conservative voting rule. A changed ID
    # needs two unique languages, no disagreement and no competing claimant.
    if pending:
        left = unique_messages(originals, japanese)
        right = unique_messages(current, japanese)
        claims = defaultdict(list)
        taken = set(matches.values())
        for key in pending:
            tokens = message_tokens(key, originals[key], japanese)
            dest = moved_destination(key, tokens, left, right)
            if dest is not None and dest not in taken:
                claims[dest].append(key)
        matches.update(uncontested(claims))
    return matches, lookup


def native_index(pack, edits, current):
    # Retain whole translated threads so a repeated sentence cannot appear
    # unique just because the pack edits only one copy. Add new scopes once.
    index = load(pack, INDEX) or {}
    def identity(key):
        return key.rsplit('-', 1)[0] if key.count('-') == 2 else key

    missing = {identity(key) for key in edits} - {identity(key) for key in index}
    if missing:
        additions = {key: row for key, row in current.items() if identity(key) in missing}
        if additions:
            index.update(additions)
            save(pack / 'Reference', index)
    return index


def add_fields(folder, index, edits, current, manifest, report):
    """Complete an index from before Student Info. What is already saved stays as it is."""
    known = {key.partition('-')[2] for key in index}
    if known.issuperset(STUDENT_FIELDS) or not any(key.partition('-')[2] in STUDENT_FIELDS for key in edits):
        return index
    if manifest['source'] == EXCELDB:
        source = rebuild(folder, INDEX, manifest, archive_index, report, 'missingProfileReference') or {}
    else:
        source = current
    added = {key: row for key, row in source.items() if key.partition('-')[2] in STUDENT_FIELDS}
    if added:
        index = added | index
        save(folder / 'Reference', index)
    return index


def unavailable_tails(current, edits, matches, groups):
    """Infer missing relationship chats for diagnostics only, after all ID recovery."""
    if not groups:
        return set()
    last = defaultdict(int)
    for key in current:
        if key.count('-') == 2:
            student, _, message = key.split('-')
            last[student] = max(last[student], int(message))

    # Both key formats end in the message ID. Modern IDs advance by ten.
    # Some legacy threads switch from short IDs to student-prefixed IDs.
    tails = defaultdict(list)
    for key in edits:
        student, _, message = key.rpartition('-')
        student = student.partition('-')[0]
        if student in last and message.isdecimal() and int(message) > last[student]:
            tails[student].append((int(message), key))
    candidates = {}
    for student, entries in tails.items():
        entries.sort()
        first = entries[0][0]
        if len(entries) < 2 or any(key in matches for _, key in entries):
            continue
        if first != last[student] + 10 and not (last[student] < int(student) and first == int(student + '0010')):
            continue
        if all(number == first + i * 10 for i, (number, _) in enumerate(entries)):
            candidates[student] = [key for _, key in entries]

    # Relationship scenario IDs append a two-digit rank to the student ID.
    # Require a later story in the original pack and an installed predecessor.
    possible = {int(group) for group in groups if str(int(group) // 100) in candidates}
    if not possible:
        return set()
    latest = defaultdict(int)
    for row in rows(Path('.import/ScenarioScript.bin')):
        group = row.int64(1)
        student = str(group // 100)
        if student in candidates:
            latest[student] = max(latest[student], group)
    return {key for group in possible if 0 < latest[str(group // 100)] < group
            for key in candidates[str(group // 100)]}


def overlays(folder, japanese, report, manifest=None, groups=None):
    edits = read_edits(folder / 'Reference/TL-TEXT' if japanese else folder, japanese)
    result = dict(messages={}, statuses={}, personal={}, profiles={})
    pending = report['unmatchedMessages'] = []
    if not edits:
        return result
    source = (manifest or {}).get('source')
    current = installed()
    refs = folder / 'Reference'
    if japanese:
        originals = japanese_index(refs)
    elif source not in (MSBA, EXCELDB):
        originals = native_index(folder, edits, current)
    else:
        originals = load(folder, INDEX)
        if originals is None and source == EXCELDB:
            originals = rebuild(folder, INDEX, manifest, archive_index, report, 'missingMessageReference') or {}
        elif originals is None:
            originals = current
            save(refs, originals)
            print(f'{folder.name}: saved initial MomoTalk references from installed tables')
        originals = add_fields(folder, originals, edits, current, manifest, report)

    profiles = {key for key in edits if key.partition('-')[2] in FIELDS}
    messages = (key for key in edits if key not in profiles)
    matches, lookup = match(messages, originals, current, japanese)
    if profiles:
        live = fan_profiles.installed()
        saved, extra = fan_profiles.references(folder, manifest or {}, profiles, originals, current, live)
        if not saved and source == EXCELDB:
            archive = source_archive(folder)
            if not archive.is_file():
                report['missingProfileReference'] = archive.name
        matches.update(fan_profiles.match(profiles, originals, current, saved, live, extra))
    unavailable = unavailable_tails(current, edits, matches, groups)
    students = {key.partition('-')[0] for key in current if key.count('-') == 2}
    for key, value in edits.items():
        student, _, rest = key.partition('-')
        dest = matches.get(key)
        if rest in FIELDS:
            if not dest:
                # Japanese sources describe many students who are not out yet.
                if rest not in STUDENT_FIELDS or key in current:
                    report.setdefault('unmatchedProfiles', []).append(key)
                continue
            if dest != key:
                report.setdefault('movedProfiles', {})[key] = dest
            number = int(dest.partition('-')[0])
            if rest in STUDENT_FIELDS:
                result['profiles'].setdefault(number, {})[rest] = value
            else:
                result['statuses' if rest == 'StatusMessage' else 'personal'][number] = value
        elif not dest:
            pending.append(f'{student}/{key if japanese else rest}')
            if student not in students or key in unavailable:
                report.setdefault('absentMessages', []).append(pending[-1])
        else:
            if dest != lookup.get(key):
                report.setdefault('movedMessages', {})[key] = dest
            result['messages'][dest] = value
    return result
