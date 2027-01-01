"""Bind profile overrides to the full Character dev name, including outfit."""
from collections import Counter
from pathlib import Path

from fan_translations.files import fingerprint, save_index
from fan_translations.models import EXCELDB
from fan_translations.references import load, read_source, save
from fan_translations.tables import archived_identities, identity
from fan_translations.matching import agrees as text_agrees, destinations
from flatbuffer import rows

INDEX = 'profile-owners-v1.json.gz'


def owners(records):
    result = {}
    for row in records:
        key = str(row['student'])
        dev = row['dev'].strip().casefold()
        if dev:
            result[key] = fingerprint(dev) if key not in result else None
    return result


def installed():
    return owners(identity('Character', row) for row in rows(Path('.import/Character.bin')))


def save_archive(folder, archive):
    source = owners(row for _, row in archived_identities(archive, ('Character',)))
    if source:
        save_index(folder / INDEX, dict(owners=source, extra={}))


def agrees(source, target):
    return (source and target and source[0] == target[0]
            and text_agrees(source[1], target[1]))


def references(folder, manifest, keys, originals, current, live):
    replacement = manifest.get('source') == EXCELDB
    data = load(folder, INDEX)
    if data is None and replacement:
        read_source(folder, lambda archive: save_archive(folder / 'Reference', archive))
        data = load(folder, INDEX)
        if data is None:
            return {}, {}
    if data is None:
        data = dict(owners={}, extra={})
    saved, extra = data['owners'], data['extra']
    counts = Counter(live.values())
    changed = False
    for key in keys:
        student = key.partition('-')[0]
        owner = live.get(student)
        source = originals.get(key)
        if not owner or counts[owner] != 1 or not agrees(source, current.get(key)):
            continue
        # Text-only sources gain an outfit anchor only after a successful
        # same-ID check. Never replace that anchor after a game update.
        if student not in saved and not replacement:
            saved[student] = owner
            changed = True
        if saved.get(student) != owner or key in extra or len(source[1]) != 1:
            continue
        # A single-language pack can corroborate future moves with other
        # official columns from its first verified install.
        excluded = manifest.get('column', 'en') if replacement else None
        extra[key] = {lang: value for lang, value in current[key][1].items()
                      if lang != excluded and lang not in source[1]}
        changed = True
    if changed:
        save(folder, INDEX, data)
    return saved, extra


def match(keys, originals, current, saved, live, extra):
    old_counts, new_counts = Counter(saved.values()), Counter(live.values())
    result = {}
    for field in {k.partition('-')[2] for k in keys}:
        suffix = '-' + field
        requested = {key.removesuffix(suffix) for key in keys if key.endswith(suffix)}
        before, after = {}, {}
        for student in requested:
            key = student + suffix
            source = originals.get(key)
            if not source or source[0] != field:
                continue
            owner = saved.get(student)
            if student in saved and not owner:
                continue
            before[student] = ([owner] if owner else [], extra.get(key, {}) | source[1])
        for key, row in current.items():
            if row and row[0] == field and key.endswith(suffix):
                student = key.removesuffix(suffix)
                owner = live.get(student)
                after[student] = ([owner] if owner else [], row[1])
        for student, dest in destinations(before, after, requested).items():
            key, target = student + suffix, dest + suffix
            owner = saved.get(student)
            if student != dest and (old_counts[owner] != 1 or new_counts[owner] != 1):
                continue
            # Additional witnesses cannot overrule the pack's own source.
            if agrees(originals[key], current[target]):
                result[key] = target
    return result
