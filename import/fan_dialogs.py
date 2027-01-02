"""Match what students say in the Main Lobby, for the Student Info popup.

Each format names a row of CharacterDialog in its own way. Here a row is <student>-<DisplayOrder>-<number>, as in
Decagrammaton. The number counts rows that share the order, which a few students have.
"""
from collections import Counter, defaultdict
from pathlib import Path
import re
import struct

from fan_translations.archives import source_tables
from fan_translations.files import read_table, save_index
from fan_translations.matching import agrees, fingerprints, moved_destination, uncontested, unique_owners
from fan_translations.models import EXCELDB, MSBA
from fan_translations.paths import english_source, japanese_source
from fan_translations.references import load, rebuild, save
from fan_translations.tables import SPOKEN, dialog_key, reference
from flatbuffer import FlatRow, rows

INDEX = 'dialogs-v1.json.gz'
FILE = SPOKEN + 'Excel'


def build(records, source=None, exclude=None):
    """Index (position, row) pairs by the name that a format gives them: [row ID, category, fingerprints]."""
    orders, groups = Counter(), Counter()
    index = {}
    for position, row in records:
        key = name = dialog_key(orders, row['student'], row['order'])
        if source == EXCELDB:
            name = str(position)
        elif source == MSBA:
            group = f"{row['costume']}_{row['category']}_{row['group']}"
            name = f'{group}_{groups[group]}'
            groups[group] += 1
        index[name] = [key, row['category'], fingerprints(row['text'], exclude)]
    return index


def installed(source=None):
    path = Path('.import') / (SPOKEN + '.bin')
    if not path.is_file():  # Imported before the popup had lines.
        return {}
    return build(readable((number, row.data) for number, row in enumerate(rows(path), 1)), source)


def readable(records, table=SPOKEN):
    for number, data in records:
        try:
            row = reference(table, FlatRow(data), None)
        except (struct.error, UnicodeError, IndexError, OverflowError):
            continue
        if row:
            yield number, row


def archive_index(archive, exclude=None, source=EXCELDB):
    for table in source_tables(archive):
        if table.name != SPOKEN:
            continue
        if table.is_raw:
            return build(readable((number, data) for number, (_, data) in enumerate(table.raw(), 1)), source, exclude)
        return build(((row['row'], row) for row in table.indexed()), source, exclude)
    return {}


def row_id(key):
    """The number can be left out, as in older branches of Decagrammaton."""
    return key + '-1' if re.fullmatch('[0-9]+-[0-9]+', key) else key


def add_japanese(base, pack):
    path = pack / 'Reference' / INDEX
    source = japanese_source(base) / FILE
    if path.exists() or not source.is_dir():
        return
    index = {}
    for file in sorted((pack / 'Reference/TL-TEXT' / FILE).glob('*.toml')):
        originals = [{row_id(key): text for key, text in read_table(folder / file.name).items()}
                     for folder in (source, english_source(base) / FILE)]
        for name in read_table(file):
            key = row_id(name)
            if key not in originals[0] or key != name and name + '-2' in originals[0]:
                continue
            index[name] = [key, None, fingerprints({language: texts.get(key, '')
                                                    for language, texts in zip(('ja', 'en'), originals)})]
    if index:
        save_index(path, index)


def read_edits(folder, japanese, table=SPOKEN):
    name = table + 'Excel'
    files = (folder / 'Reference/TL-TEXT' / name).glob('*.toml') if japanese else [folder / (name + '.toml')]
    texts = {key.removesuffix('-Text'): text for file in sorted(files) for key, text in read_table(file).items()}
    return texts if japanese else {row_id(key): text for key, text in texts.items()}


def scope(name, source):
    return name.rpartition('_')[0] if source == MSBA else name.partition('-')[0]


def references(folder, manifest, edits, japanese, report):
    source = manifest.get('source')
    index = load(folder, INDEX) or {}
    if japanese:
        return index
    if source == EXCELDB:
        return index or rebuild(folder, INDEX, manifest, archive_index, report, 'missingLineReference') or {}
    # Like other text without its original, these start from the first extract that has the student.
    missing = {scope(name, source) for name in edits} - {scope(name, source) for name in index}
    if not missing:
        return index
    added = {name: row for name, row in installed(source).items() if scope(name, source) in missing}
    if source == MSBA:
        # Its rows are only counted, so a group of another size could belong to another version of the game.
        sizes, known = (Counter(scope(name, source) for name in names) for names in (edits, added))
        uncertain = {group for group in missing if known[group] and sizes[group] != known[group]}
        added = {name: row for name, row in added.items() if scope(name, source) not in uncertain}
        if uncertain:
            report['uncertainLines'] = [name for name in edits if scope(name, source) in uncertain]
    if added:
        index |= added
        save(folder, INDEX, index)
    return index


def match(edits, originals, current):
    """Find the installed row of each text.

    A row that moved needs two languages that are unique to its student and lobby.
    """
    def tokens(key, category, texts):
        for token in texts.items():
            yield key.partition('-')[0], category, *token

    matches, pending = {}, []
    for name in edits:
        if not (source := originals.get(name)):
            continue
        key, category, texts = source
        row = current.get(key)
        if row and category in (None, row[1]) and agrees(texts, row[2]):
            matches[name] = key
        elif len(texts) >= 2 and category is not None:
            pending.append(name)
    if pending:
        before = unique_owners((token, name) for name, row in originals.items() for token in tokens(*row))
        after = unique_owners((token, key) for key, row in current.items() for token in tokens(*row))
        claims, taken = defaultdict(list), set(matches.values())
        for name in pending:
            dest = moved_destination(name, tokens(*originals[name]), before, after)
            if dest is not None and dest not in taken:
                claims[dest].append(name)
        matches |= uncontested(claims)
    return matches


def overlays(folder, manifest, japanese, report, targets):
    """Return the text of each row that the popup shows. The table also has lines for other places."""
    edits = read_edits(folder, japanese) if targets else {}
    if not edits or not (current := installed()):
        return {}
    originals = references(folder, manifest, edits, japanese, report)
    edits = {name: text for name, text in edits.items() if text.strip()}
    matches = match(edits, originals, current)
    unmatched = [name for name in edits if name not in matches and name in originals and originals[name][0] in targets]
    if unmatched:
        report['unmatchedLines'] = unmatched
    found = {name: key for name, key in matches.items() if key in targets}
    if moved := {name: key for name, key in found.items() if originals[name][0] != key}:
        report['movedLines'] = moved
    return {key: edits[name].strip() for name, key in found.items()}
