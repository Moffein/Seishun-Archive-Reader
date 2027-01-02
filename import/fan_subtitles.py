"""Match the lines of the Voice Recap, for the Student Info popup.

A line is known by the ID of its subtitle, such as 10049_0010. These did not change between the builds checked so
far, so nothing is moved here. Decagrammaton uses <student>-<group>-<number>, where the number counts rows.
"""
from collections import Counter
from pathlib import Path
import re

from fan_dialogs import read_edits, readable
from fan_translations.archives import source_tables
from fan_translations.files import read_table, save_index
from fan_translations.matching import agrees, fingerprints
from fan_translations.models import DECAGRAMMATON, EXCELDB
from fan_translations.paths import english_source, japanese_source
from fan_translations.references import load, rebuild, save
from fan_translations.tables import SUBTITLES
from flatbuffer import rows

INDEX = 'subtitles-v1.json.gz'  # By table, since ExcelDB Replacement only numbers the rows of each.
READING = re.compile('（[ぁ-ゖー]+）')  # Of the name before it.


def evidence(texts, exclude=None):
    """Compare only letters and digits. The Japanese version differs in line breaks, pauses and readings."""
    plain = {language: READING.sub('', text) for language, text in texts.items()}
    return fingerprints({language: ''.join(filter(str.isalnum, text)) or text for language, text in plain.items()},
                        exclude)


def build(records, source=None, exclude=None):
    """Index (position, row) pairs by the name that a format gives them: [subtitle ID, fingerprints]."""
    counts = Counter()
    index = {}
    for position, row in records:
        name = row['cue']
        if source == EXCELDB:
            name = str(position)
        elif source == DECAGRAMMATON:
            group = f"{row['group']}-{row['cvGroup']}"
            counts[group] += 1
            name = f'{group}-{counts[group]}'
        index[name] = [row['cue'], evidence(row['text'], exclude)]
    return index


def installed(table, source=None):
    path = Path('.import') / (table + '.bin')
    if not path.is_file():  # Imported before the popup had the recap.
        return {}
    return build(readable(((number, row.data) for number, row in enumerate(rows(path), 1)), table), source)


def archive_index(archive, exclude=None, source=EXCELDB):
    index = {}
    for table in source_tables(archive):
        if table.name not in SUBTITLES:
            continue
        if table.is_raw:
            records = readable(((number, data) for number, (_, data) in enumerate(table.raw(), 1)), table.name)
        else:
            records = ((row['row'], row) for row in table.indexed())
        index[table.name] = build(records, source, exclude)
    return index


def add_japanese(base, pack):
    path = pack / 'Reference' / INDEX
    if path.exists():
        return
    index = {}
    for table in SUBTITLES:
        folder = table + 'Excel'
        lines = {}
        for file in sorted((pack / 'Reference/TL-TEXT' / folder).glob('*.toml')):
            japanese, english = (read_table(source / folder / file.name)
                                 for source in (japanese_source(base), english_source(base)))
            for name in read_table(file):
                if name in japanese:
                    lines[name] = [None, evidence(dict(ja=japanese[name], en=english.get(name, '')))]
        if lines:
            index[table] = lines
    if index:
        save_index(path, index)


def references(folder, manifest, edits, current, japanese, report):
    index = load(folder, INDEX) or {}
    if japanese:
        return index
    if manifest.get('source') == EXCELDB:
        return index or rebuild(folder, INDEX, manifest, archive_index, report, 'missingRecapReference') or {}
    # Like other text without its original, these start from the first extract that has the line.
    found = False
    for table, texts in edits.items():
        known = index.setdefault(table, {})
        added = {name: current[table][name] for name in texts if name not in known and name in current[table]}
        known |= added
        found |= bool(added)
    if found:
        save(folder, INDEX, index)
    return index


def overlays(folder, manifest, japanese, report, targets):
    """Return the text of each line that the popup shows, by subtitle ID. The tables have lines for other places too."""
    edits = {table: texts for table in SUBTITLES if targets and (texts := read_edits(folder, japanese, table))}
    current = {table: installed(table, DECAGRAMMATON if japanese else None) for table in edits}
    if not any(current.values()):
        return {}
    index = references(folder, manifest, edits, current, japanese, report)
    result, unmatched = {}, []
    for table, texts in edits.items():
        originals = index.get(table, {})
        for name, text in texts.items():
            if not text.strip() or name not in originals:
                continue
            key, original = originals[name]
            row = current[table].get(name if japanese else key)
            if (key or row and row[0]) not in targets:
                continue
            if row and agrees(original, row[1]):
                result[row[0]] = text.strip()
            else:
                unmatched.append(name)
    if unmatched:
        report['unmatchedRecap'] = unmatched
    return result
