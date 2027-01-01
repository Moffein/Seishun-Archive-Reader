"""Match display rows inside a single original scenario group, never across branches."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import zipfile
import zlib

from fan_translations import files
from fan_translations.models import ScenarioReferences
from fan_translations.paths import source_archive
from fan_translations.matching import consensus, uncontested, unique_owners
from fan_translations.archives import replacement_tables
from fan_translations.scenario_rows import COLUMNS, add_checksum, archived_rows, has_text, row_key
from fan_translations.tables import SCENARIO
from flatbuffer import rows

LEGACY_INDEX = 'source-rows.json.gz'
INDEX = 'source-rows-v2.json.gz'


def save_index(folder, index):
    files.save_index(folder / INDEX, index)


def load_index(folder):
    return files.load_index(folder / INDEX)


def references(folder, archive_path, expected):
    if (folder / INDEX).is_file():
        return load_index(folder)
    def legacy():
        previous = folder / LEGACY_INDEX
        return files.load_index(previous) if previous.is_file() else {}

    if not archive_path.is_file():
        print(f'No {archive_path}. Only Korean matching is available.')
        return legacy()

    # Rebuild missing row fingerprints from the preserved ScenarioScript index.
    # Never reopen a database or replace editable translations.
    signatures, result = {}, defaultdict(list)
    try:
        with zipfile.ZipFile(archive_path) as archive:
            table = replacement_tables(archive, (SCENARIO,)).get(SCENARIO)
            if not table:
                raise ValueError('No ScenarioScript table')
            for group, line, branch, texts in archived_rows(table):
                if has_text(texts):
                    add_checksum(signatures, group, line, branch, texts['ko'])
                    result[str(group)].append(row_key(line, branch, texts['ko'], texts))
        if {str(k): v.hexdigest() for k, v in signatures.items()} != expected:
            raise ValueError('Archive does not match the pack source signatures')
    except (ValueError, KeyError, OSError, EOFError, zlib.error, zipfile.BadZipFile) as error:
        print(f'Cannot upgrade {archive_path}: {error}. Using Korean matching only.')
        return legacy()
    save_index(folder, result)
    return result


def positions(rows, visual=False):
    def tokens():
        for index, row in enumerate(rows):
            _, exact, layout = row[:3]
            if exact:
                yield (layout if visual and layout else exact), index

    return unique_owners(tokens())


def language_positions(rows, lang):
    # Older references may contain only script and layout fingerprints.
    return unique_owners((row[3][lang], index) for index, row in enumerate(rows)
                         if len(row) > 3 and row[3].get(lang))


def language_matches(old, new, pairs, used, column):
    # Count repeats across the whole group, including already matched rows.
    votes = defaultdict(dict)
    for lang in COLUMNS:
        if lang == column:
            continue
        right = language_positions(new, lang)
        for token, source in language_positions(old, lang).items():
            dest = right.get(token)
            if source is not None and source not in pairs and dest is not None:
                votes[source][lang] = dest

    claims = defaultdict(list)
    for source, languages in votes.items():
        # A single unique translation verifies an unchanged raw line only.
        dest = consensus(list(languages.values()), minimum=1)
        if dest is None or dest in used:
            continue
        if len(languages) == 1 and old[source][0] != new[dest][0]:
            continue
        claims[dest].append(source)
    for source, dest in uncontested(claims):
        pairs[source] = (dest, 'fallback:' + '+'.join(votes[source]))


def match(old, new, column=None, *, native=False):
    """Return original raw line -> (installed raw line, matching method)."""
    pairs = {}
    used = set()
    for visual in (False, True):
        left, right = positions(old, visual), positions(new, visual)
        for key, i in left.items():
            j = right.get(key)
            if i is None or j is None:
                continue
            if i in pairs or j in used:
                continue
            method = 'same' if old[i][0] == new[j][0] else 'moved'
            pairs[i] = (j, 'presentation' if visual else method)
            used.add(j)

    # Repeated lines need an equal span between confirmed neighbors. At either
    # boundary require one real anchor. Reject insertions, swaps or unequal runs.
    anchors = [(-1, -1)] + sorted((i, j) for i, (j, _) in pairs.items()) + [(len(old), len(new))]
    if len(anchors) > 2:
        for (a, b), (c, d) in zip(anchors, anchors[1:]):
            if c - a != d - b or c == a + 1:
                continue
            span = [(i, b + i - a) for i in range(a + 1, c)]
            if all(j not in used and old[i][1] and old[i][1] == new[j][1] for i, j in span):
                for i, j in span:
                    pairs[i] = (j, 'context')
                    used.add(j)
    if native or column in COLUMNS:
        language_matches(old, new, pairs, used, column)
    return {old[i][0]: (new[j][0], method) for i, (j, method) in pairs.items()}


def reconcile(groups, originals, installed, report, column=None, *, native=False):
    for group in list(groups):
        lines = groups[group]
        matches = match(originals.get(str(group), []), installed.get(group, []), column, native=native)
        translated = {}
        pending = []
        for line, text in lines.items():
            if line not in matches:
                pending.append(line)
                continue
            target, method = matches[line]
            translated[target] = text
            if target != line:
                report.setdefault('movedRows', {}).setdefault(group, {})[line] = target
            report['matched'][method] += 1
        if pending:
            report['unresolved'][group] = pending
        if translated:
            groups[group] = translated
        else:
            del groups[group]


def installed_rows(groups, legacy=None):
    """Index all display rows, including untranslated neighbors and repeated lines."""
    installed = defaultdict(list)
    positions = Counter()
    for row in rows(Path('.import/ScenarioScript.bin')):
        group = row.int64(1)
        if group not in groups:
            continue
        positions[group] += 1
        branch, korean = row.int32(2), row.text(9)
        texts = {lang: row.text(slot) for slot, lang in enumerate(COLUMNS, 10)}
        if legacy is not None:
            # Preserve the original whole-group fingerprint for migration.
            legacy[group].update(json.dumps([branch, korean, texts['ja'], texts['en']],
                                            ensure_ascii=False).encode())
        if any(value.strip() for value in texts.values()):
            installed[group].append(row_key(positions[group], branch, korean, texts))
    return installed


def native_matches(folder, groups, saved, report):
    reference = folder / 'Reference'
    originals = load_index(reference) if (reference / INDEX).exists() else {}
    if not isinstance(originals, dict):
        raise ValueError(f'Invalid {INDEX}')
    hashes = defaultdict(hashlib.sha256)
    installed = installed_rows(groups, hashes)
    changed = {}
    added = False
    for group in list(groups):
        key = str(group)
        current = installed.get(group, [])
        if key not in originals and current:
            digest = hashes[group].hexdigest()
            if saved.setdefault(key, digest) == digest:
                originals[key] = current
                added = True
            else:
                print(f'{folder.name}: changed group {group} needs its original reference for migration')
        if not current or originals.get(key) != current:
            changed[group] = groups.pop(group)
    report['matched']['intact'] = sum(map(len, groups.values()))
    # Native edits live outside the official source, so all localized columns can vote.
    reconcile(changed, originals, installed, report, native=True)
    groups.update(changed)
    return originals if added else None


def anchor(folder, groups, *, replacement=False, report=None, column=None):
    """Move lines to their current rows, removing from groups every line without a safe match.

    Return the references to save once the pack has compiled.
    """
    path = folder / 'Reference' / 'groups.json'
    saved = files.read_json(path) if path.exists() else {}
    if not isinstance(saved, dict):
        raise ValueError('Expected Reference/groups.json to be an object')
    if report is None:
        report = dict(matched=Counter(), unresolved={})
    source_path = path.with_name('source-groups.json')
    if not replacement and not source_path.is_file():
        index = native_matches(folder, groups, saved, report)
        return ScenarioReferences(path, saved, index)

    source = files.read_json(source_path) if source_path.is_file() else None
    if not isinstance(source, dict):
        raise ValueError('Invalid or missing Reference/source-groups.json')
    positions = Counter()
    signatures = {}
    for row in rows(Path('.import/ScenarioScript.bin')):
        group = row.int64(1)
        if group not in groups:
            continue
        positions[group] += 1
        if any(row.text(slot).strip() for slot in (13, 10, 11, 12)):
            add_checksum(signatures, group, positions[group], row.int32(2), row.text(9))
    pending = [group for group in groups if group not in signatures
               or signatures[group].hexdigest() != source.get(str(group))]
    changed = {group: groups.pop(group) for group in pending}
    report['matched']['intact'] = sum(map(len, groups.values()))
    if changed:
        archive = source_archive(folder)
        if column and not (path.parent / INDEX).exists() and not archive.is_file():
            report['missingScenarioReference'] = archive.name
        originals = references(path.parent, archive, source)
        reconcile(changed, originals, installed_rows(changed), report, column)
        groups.update(changed)
    return ScenarioReferences(path, saved, None)
